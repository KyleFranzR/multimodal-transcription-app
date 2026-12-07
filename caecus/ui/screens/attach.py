from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from caecus.ui import theme as T
from caecus.ui.screens.base import Screen
from caecus.ui.widgets import Card, make_tappable, primary_button, secondary_button

from caecus.ui.player import fmt_time
from caecus.ui.services import DEFAULT_LANGUAGE, LANGUAGES, load_language, save_language

PLACEHOLDER = "Type, paste, or press Speak..."
DEFAULT_MIC = "System default"

MAX_RECORD_SECONDS = 120  # auto stopper recording

def _types(label, exts):
    patterns = " ".join(f"*{e} *{e.upper()}" for e in exts)
    return [(label, patterns)]


CATEGORIES = (
    ("image", "Images", ".bmp, .jpeg, .png", _types("Images", (".bmp", ".jpeg", ".jpg", ".png"))),
    ("document", "Documents", ".txt, .docx, .pdf", _types("Documents", (".txt", ".docx", ".pdf"))),
    ("audio", "Audio", ".wav, .mp3, .ogg", _types("Audio", (".wav", ".mp3", ".ogg"))),
    ("video", "Video", ".mp4, .mov", _types("Video", (".mp4", ".mov"))),
)


class AttachScreen(Screen):
    name = "attach"
    heading = "Import / attach"
    subheading = "Choose one file, speak, or enter text."
    step = 1

    def build(self):
        ws = self.workspace
        ws.grid_columnconfigure(0, weight=488, uniform="main")
        ws.grid_columnconfigure(1, weight=268, uniform="main")
        ws.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(ws, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure((0, 1), weight=1, uniform="cat")
        left.grid_rowconfigure((0, 1), weight=1, uniform="cat")
        for idx, (kind, label, formats, types) in enumerate(CATEGORIES):
            self._category_card(left, idx, kind, label, formats, types)

        right = ctk.CTkFrame(ws, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)
        self._text_card(right)

        self.actions.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self.actions, text="Select a category to browse for a file.",
                     font=T.font(13), text_color=T.MUTED).grid(row=0, column=0, sticky="w", pady=10)
        ctk.CTkLabel(self.actions, text="Physical keyboard supported",
                     font=T.font(13), text_color=T.MUTED).grid(row=0, column=2, sticky="e", pady=10)

    # ---- widgets -------------------------------------------------------
    def _category_card(self, parent, idx, kind, label, formats, types):
        col, row = idx % 2, idx // 2
        card = Card(parent)
        card.grid(row=row, column=col, sticky="nsew",
                  padx=(0, 6) if col == 0 else (6, 0), pady=(0, 6) if row == 0 else (6, 0))
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 0))
        browse = ctk.CTkLabel(top, text="Browse >", font=T.font(12), text_color=T.PRIMARY)
        browse.pack(side="right")
        name = ctk.CTkLabel(card, text=label, font=T.font(18, "bold"), text_color=T.TEXT, anchor="w")
        name.pack(fill="x", padx=14, pady=(14, 0))
        fmt = ctk.CTkLabel(card, text=formats, font=T.font(13), text_color=T.MUTED, anchor="w")
        fmt.pack(fill="x", padx=14, pady=(6, 0))
        make_tappable(lambda k=kind, t=types: self._browse(k, t), card, top, browse, name, fmt)

    def _text_card(self, parent):
        """One card for both ways of entering text: typing and speaking."""
        card = Card(parent)
        card.grid(row=0, column=0, sticky="nsew")
        card.pack_propagate(False)  # huwag baguhin ang laki ng card ayon sa laman
        self._recorder, self._rec_after = None, None
        self._dictation, self._base_text = None, ""

        mic_row = ctk.CTkFrame(card, fg_color="transparent")
        mic_row.pack(side="top", fill="x", padx=12, pady=(12, 6))
        ctk.CTkLabel(mic_row, text="Speak or type", font=T.font(14, "bold"), text_color=T.TEXT,
                     anchor="w").pack(side="left")
        self._mic_menu = ctk.CTkOptionMenu(
            mic_row, values=[DEFAULT_MIC], width=150, height=26, font=T.font(11),
            dropdown_font=T.font(12), fg_color=T.BG, button_color=T.BORDER,
            button_hover_color=T.PRIMARY_TINT, text_color=T.TEXT, command=self._on_mic)
        self._mic_menu.pack(side="right")

        # Pack the buttons from the bottom first so the text box only takes the space left over.
        self._use_button = secondary_button(card, "Use this text", self._use_typed)
        self._use_button.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        speak_row = ctk.CTkFrame(card, fg_color="transparent")
        speak_row.pack(side="bottom", fill="x", padx=12, pady=8)
        self._lang_menu = ctk.CTkOptionMenu(
            speak_row, values=list(LANGUAGES), width=100, height=44, font=T.font(13),
            dropdown_font=T.font(13), fg_color=T.BG, button_color=T.BORDER,
            button_hover_color=T.PRIMARY_TINT, text_color=T.TEXT, command=self._on_language)
        self._lang_menu.set(DEFAULT_LANGUAGE)
        self._lang_menu.pack(side="left", padx=(0, 8))
        self._speak_button = primary_button(speak_row, "Speak", self._speak)
        self._speak_button.pack(side="left", fill="x", expand=True)

        self.entry = ctk.CTkTextbox(card, height=48, wrap="word", fg_color=T.BG, border_width=1,
                                    border_color=T.BORDER, text_color=T.MUTED, font=T.font(13))
        self.entry.pack(side="top", fill="both", expand=True, padx=12)
        self._placeholder_on = True
        self.entry.insert("1.0", PLACEHOLDER)
        self.entry.bind("<FocusIn>", self._entry_focus_in, add="+")
        self.entry.bind("<FocusOut>", self._entry_focus_out, add="+")

    # ---- placeholder handling -----------------------------------------
    def _entry_focus_in(self, _event=None):
        if self._placeholder_on and self._dictation is None:
            self.entry.delete("1.0", "end")
            self.entry.configure(text_color=T.TEXT)
            self._placeholder_on = False

    def _entry_focus_out(self, _event=None):
        if self._dictation is None and not self.entry.get("1.0", "end-1c").strip():
            self.entry.delete("1.0", "end")
            self.entry.insert("1.0", PLACEHOLDER)
            self.entry.configure(text_color=T.MUTED)
            self._placeholder_on = True

    def _typed_text(self):
        return "" if self._placeholder_on else self.entry.get("1.0", "end-1c")

    # ---- actions (navigation is wired up in later slices) --------------
    def on_show(self, **ctx):
        self.entry.delete("1.0", "end")
        self._placeholder_on = False
        self._entry_focus_out()
        self._load_mics()
        self._load_language()
        self.refresh_status()

    def _language(self):
        choice = self._lang_menu.get()
        return choice if choice in LANGUAGES else DEFAULT_LANGUAGE

    def refresh_status(self):
        t, lang = self.app.transcriber, self._language()
        state = t.state(lang)
        if state == "error":
            self.app.status.set(f"{lang} speech engine failed to load: {t.error(lang)}"[:150], "error")
        elif state == "ready":
            self.app.status.set(f"Ready for import  |  {lang} speech engine ready", "ok")
        else:
            self.app.status.set(f"Loading {lang} speech engine...  |  Documents, images and typed text are ready",
                                "warn")

    def _load_language(self):
        self._lang_menu.set(load_language())
        self._ensure_language_loaded()

    def _on_language(self, choice):
        save_language(choice)
        self._ensure_language_loaded()
        if self._dictation is None:
            self.refresh_status()

    def _ensure_language_loaded(self):
        """Load the chosen language's model in the background and update the status when it is done."""
        lang = self._language()
        t = self.app.transcriber
        t.start_loading(lang)
        if t.state(lang) == "loading":
            self.after(300, self._watch_loading, lang)

    def _watch_loading(self, lang):
        if self.app.transcriber.state(lang) == "loading":
            self.after(300, self._watch_loading, lang)
        elif self._dictation is None and self._language() == lang and self.app._current is self:
            self.refresh_status()

    def _browse(self, kind, types):
        path = filedialog.askopenfilename(
            parent=self.app, title=f"Select a {kind} file", initialdir=self.app.last_dir, filetypes=types)
        if not path:
            return
        self.app.last_dir = str(Path(path).parent)
        self.app.show("preview", path=path, kind=kind)

    def _speak(self):
        """The Speak button: starts a recording, or stops the one that is running."""
        if self._recorder is not None:
            self._stop_recording()
            return
        if self._dictation is not None:
            return  # still finishing the previous recording
        lang = self._language()
        self._ensure_language_loaded()
        if self.app.transcriber.state(lang) == "error":
            self.refresh_status()
            return
        try:
            from caecus.ui.dictation import Dictation
            from caecus.ui.recorder import Recorder
            rec = Recorder()
            rec.start()
        except Exception as exc:
            self.app.status.set(f"Cannot start recording: {exc}"[:150], "error")
            return
        self._base_text = self._typed_text().rstrip()
        self._recorder = rec
        self._dictation = Dictation(rec, self.app.transcriber, lang)
        self._set_busy(True)
        self._show_spoken("")
        self._speak_button.configure(text="Stop  00:00", fg_color=T.DANGER, hover_color="#8F2B2B")
        self.app.repaint_soon()
        self._tick()

    def _tick(self):
        rec = self._recorder
        if rec is None:
            return
        secs = rec.elapsed()
        if secs >= MAX_RECORD_SECONDS:
            self._stop_recording()
            return
        label = f"Stop  {fmt_time(secs)}"
        if self._speak_button.cget("text") != label:
            self._speak_button.configure(text=label)
        self._show_spoken(self._dictation.text)
        lang = self._dictation.language
        if self.app.transcriber.state(lang) == "ready":
            self.app.status.set("Listening...  Press Stop when you are done", "warn")
        else:
            self.app.status.set(f"Recording...  Words appear once the {lang} speech engine has loaded", "warn")
        self._rec_after = self.after(200, self._tick)

    def _cancel_timer(self):
        if self._rec_after is not None:
            try:
                self.after_cancel(self._rec_after)
            except Exception:
                pass
            self._rec_after = None

    def _show_spoken(self, spoken):
        """Show the text that was already in the box followed by the spoken words."""
        text = " ".join(part for part in (self._base_text, spoken) if part)
        if not self._placeholder_on and self.entry.get("1.0", "end-1c") == text:
            return
        self.entry.configure(state="normal", text_color=T.TEXT)
        self.entry.delete("1.0", "end")
        self.entry.insert("1.0", text)
        self.entry.see("end")
        self._placeholder_on = False
        if self._dictation is not None:
            self.entry.configure(state="disabled")  # no typing while words are coming in

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for widget in (self._mic_menu, self._lang_menu, self._use_button, self.entry):
            widget.configure(state=state)

    def _show_idle(self):
        self._dictation = None
        self._set_busy(False)
        self._speak_button.configure(text="Speak", state="normal", fg_color=T.PRIMARY,
                                     hover_color=T.PRIMARY_HOVER)
        if not self._placeholder_on and self.app.focus_get() is not self.entry._textbox:
            self._entry_focus_out()  # bring the placeholder back if the box is empty
        self.app.repaint_soon()

    def _stop_recording(self):
        rec, self._recorder = self._recorder, None
        self._cancel_timer()
        if rec is None:
            return
        path, problem = None, ""
        try:
            path = rec.stop()
        except Exception as exc:
            problem = f"Could not save the recording: {exc}"[:150]
        if not problem and (path is None or rec.elapsed() < 0.5):
            problem = "Recording was too short, please try again"
        if problem:
            self._dictation.cancel()
            self._show_spoken("")
            self._show_idle()
            self.app.status.set(problem, "error" if problem.startswith("Could") else "warn")
            return
        self._dictation.finish(path)
        self._speak_button.configure(text="Transcribing...", state="disabled")
        self.app.status.set("Finishing the transcription...", "warn")
        self._wait_for_text()

    def _wait_for_text(self):
        job = self._dictation
        if not job.done:
            self._show_spoken(job.text)
            self._rec_after = self.after(200, self._wait_for_text)
            return
        self._rec_after = None
        self._show_spoken(job.text)
        self._show_idle()
        if job.error:
            self.app.status.set(f"Transcription failed: {job.error}"[:150], "error")
        elif not job.text:
            self.app.status.set("No speech was recognised, please try again", "warn")
        else:
            self.app.status.set("Speech added  |  Check the text, then press Use this text", "ok")

    def on_hide(self):
        # umalis sa screen habang nagre-record: itapon ang recording
        self._cancel_timer()
        rec, self._recorder = self._recorder, None
        if rec is not None:
            try:
                rec.cancel()
            except Exception:
                pass
        if self._dictation is not None:
            self._dictation.cancel()
        self._show_idle()

    def _use_typed(self):
        text = self._typed_text()
        if not text.strip():
            self.app.status.set("Type or paste some text first", "warn")
            return
        self.app.show("edit", text=text, source="Typed text")

    def _load_mics(self):
        try:
            from caecus.ui import recorder
            names = [DEFAULT_MIC] + recorder.input_devices()
            saved = recorder.load_choice()
        except Exception:
            return  # walang sounddevice: ipapakita ng Speak ang error
        self._mic_menu.configure(values=names)
        self._mic_menu.set(saved if saved in names else DEFAULT_MIC)

    def _on_mic(self, choice):
        try:
            from caecus.ui import recorder
            recorder.save_choice("" if choice == DEFAULT_MIC else choice)
        except Exception:
            pass