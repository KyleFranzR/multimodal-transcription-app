from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from caecus.processors import braille
from caecus.ui import theme as T
from caecus.ui.screens.base import Screen
from caecus.ui.widgets import Card, primary_button, secondary_button

from caecus.ui import embosser

GRADE = "Grade 2"
LANGUAGE_CHOICES = {"Auto": braille.AUTO, "English": braille.ENGLISH, "Filipino": braille.FILIPINO}


def layout_stats(text):
    """Cells, lines and pages, wrapped the same way as for the embosser."""
    pages = embosser.paginate(text)
    return len(text.replace("\n", "")), sum(map(len, pages)), len(pages)


class BrailleScreen(Screen):
    name = "braille"
    step = 4
    heading = "Braille conversion"
    subheading = "Review the braille output."

    def build(self):
        self._source, self._text_in = "", ""
        self._used = []
        ws = self.workspace
        ws.grid_columnconfigure(0, weight=1)
        ws.grid_rowconfigure(0, weight=1)
        card = Card(ws)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 8))
        head.grid_columnconfigure(0, weight=1)
        self.source_label = ctk.CTkLabel(head, text="", font=T.font(13), text_color=T.MUTED, anchor="w")
        self.source_label.grid(row=0, column=0, sticky="w")
        self.language = ctk.CTkSegmentedButton(
            head, values=list(LANGUAGE_CHOICES), font=T.font(13), command=lambda _v: self._convert(),
            fg_color=T.BAR, unselected_color=T.BAR, unselected_hover_color=T.BORDER,
            selected_color=T.PRIMARY_TINT, selected_hover_color=T.PRIMARY_TINT, text_color=T.TEXT)
        self.language.set("Auto")
        self.language.grid(row=0, column=1, sticky="e", padx=(0, 12))
        self.output_label = ctk.CTkLabel(head, text="Braille output", font=T.font(13), text_color=T.PRIMARY)
        self.output_label.grid(row=0, column=2, sticky="e")

        ctk.CTkFrame(card, fg_color=T.BORDER, height=1, corner_radius=0).grid(row=1, column=0, sticky="ew")
        self.box = ctk.CTkTextbox(card, wrap="word", fg_color=T.CARD, text_color=T.TEXT,
                                  font=T.font(20), border_width=0)
        self.box.grid(row=2, column=0, sticky="nsew", padx=12, pady=(8, 10))

        self._ok = False
        self.box.bind("<KeyRelease>", lambda _e: self._update_info())
        
        self.actions.grid_columnconfigure(3, weight=1)
        secondary_button(self.actions, "< Back to edit", self._back, width=150).grid(row=0, column=0, padx=(0, 8))
        secondary_button(self.actions, "Copy", self._copy, width=100).grid(row=0, column=1, padx=(0, 8))
        secondary_button(self.actions, "Save braille...", self._save, width=160).grid(row=0, column=2)
        self.print_btn = primary_button(self.actions, "Print", self._print, width=120)
        self.print_btn.grid(row=0, column=4, padx=(0, 8))
        secondary_button(self.actions, "Convert another", self._again, width=170).grid(row=0, column=5)

    def on_show(self, text="", source="", **ctx):
        if text != self._text_in:
            self.language.set("Auto")  # a language picked for one text does not carry over
        self._source, self._text_in = source, text
        self.source_label.configure(text="" if source == "Typed text" else f"From {source}")
        self._convert()

    def _convert(self):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        try:
            output, self._used, skipped = braille.translate(
                self._text_in, LANGUAGE_CHOICES[self.language.get()])
            self.box.insert("1.0", output)
            self._ok = True
            if skipped:
                self.app.status.set(f"Converted, but skipped characters with no braille sign: "
                                    f"{' '.join(skipped)}"[:150], "warn")
            else:
                self.app.status.set("Braille conversion complete", "ok")
        except Exception as exc:
            self._ok = False
            self.box.insert("1.0", f"Could not convert to braille ({exc})")
            self.app.status.set(f"Braille conversion failed: {exc}"[:150], "error")
        self._update_info()
        self.box.see("1.0")

    def _update_info(self):
        if not self._ok:
            self.output_label.configure(text="Braille output")
            return
        cells, lines, pages = layout_stats(self._braille())
        languages = " + ".join(braille.LANGUAGE_NAMES[code] for code in self._used)
        self.output_label.configure(
            text=f"{GRADE} {languages}  |  {cells} cells  |  {lines} lines  |  "
                 f"{pages} page{'s' if pages != 1 else ''}")

    def _braille(self):
        return self.box.get("1.0", "end-1c")

    def _back(self):
        self.app.show("edit", text=self._text_in, source=self._source)

    def _copy(self):
        self.app.clipboard_clear()
        self.app.clipboard_append(self._braille())
        self.app.update()
        self.app.status.set("Copied to clipboard", "ok")

    def _save(self):
        stem = Path(self._source).stem if self._source and self._source != "Typed text" else "caecus-braille"
        path = filedialog.asksaveasfilename(
            parent=self.app, title="Save braille", initialdir=self.app.last_dir, initialfile=f"{stem}.txt",
            defaultextension=".txt", filetypes=[("Text file", "*.txt"), ("Braille ready file", "*.brf")])
        if not path:
            return
        try:
            if Path(path).suffix.lower() == ".brf":
                data = braille.to_brf(embosser.paginate(self._braille())).encode("ascii")
            else:
                data = self._braille().encode("utf-8")
            Path(path).write_bytes(data)
        except (OSError, braille.BrailleError) as exc:
            self.app.status.set(f"Could not save: {exc}"[:150], "error")
            return
        self.app.last_dir = str(Path(path).parent)
        self.app.status.set(f"Saved {Path(path).name}", "ok")

    def _again(self):
        self.app.show("attach")

    def _print(self):
        text = self._braille()
        if not self._ok or not text.strip():
            self.app.status.set("Nothing to print", "warn")
            return
        pages = embosser.paginate(text)
        n = len(pages)
        label = f"{n} page{'s' if n != 1 else ''}"
        try:
            embosser.send_pages(pages)
        except embosser.EmbosserError as exc:
            self.app.status.set(f"Cannot print ({label} ready): {exc}"[:150], "warn")
            return
        except Exception as exc:
            self.app.status.set(f"Print failed: {exc}"[:150], "error")
            return
        self.app.status.set(f"Sent {label} to the embosser", "ok")