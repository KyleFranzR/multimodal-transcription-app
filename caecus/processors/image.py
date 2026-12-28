from pathlib import Path
from PIL import Image, ImageOps

from caecus.services.ocr import read_text


def open_image(path):
    """Image.open that can also read the HEIC photos of iPhones."""
    if Path(path).suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        pillow_heif.register_heif_opener()
    return Image.open(path)


class ImageProcessor:
    def __init__(self):
        self.supported_extensions = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif", ".bmp"}

    def process(self, file_path: str, progress_callback=None, is_cancelled=None) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {file_path}")

        ext = path.suffix.lower()
        if ext not in self.supported_extensions:
            raise ValueError(f"Unsupported image extension: {ext}")

        if is_cancelled and is_cancelled():
            return ""

        if progress_callback:
            progress_callback(0.2)

        with open_image(path) as img:
            img = ImageOps.exif_transpose(img)  # honour camera rotation
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                white = Image.new("RGBA", img.size, (255, 255, 255, 255))
                white.alpha_composite(img)  # transparent pixels become white, not black
                img = white
            img = img.convert("RGB")
            img.thumbnail((3000, 3000), Image.Resampling.BILINEAR)  # only makes larger photos smaller

            if is_cancelled and is_cancelled():
                return ""

            text = read_text(img)

        if progress_callback:
            progress_callback(1.0)

        return text.strip()

