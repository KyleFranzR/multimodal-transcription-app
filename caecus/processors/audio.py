import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from caecus import config


def _ffmpeg():
    """The system FFmpeg, or the copy that comes with imageio-ffmpeg."""
    path = shutil.which("ffmpeg")
    if path is None:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
    return path


def probe(path):
    """(has an audio track, length in seconds or None if unknown)."""
    info = subprocess.run([_ffmpeg(), "-hide_banner", "-nostdin", "-i", str(path)],
                          capture_output=True).stderr.decode(errors="ignore")
    if "Input #0" not in info:
        raise RuntimeError("the file is damaged or not a supported format")
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    seconds = None
    if length:
        hours, minutes, secs = length.groups()
        seconds = int(hours) * 3600 + int(minutes) * 60 + float(secs)
    return bool(re.search(r"Stream #0.*: Audio:", info)), seconds


def read_audio(path):
    """Yield the sound of an audio or video file as float32 mono pieces, decoded while it is read."""
    command = [_ffmpeg(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1",
               "-ar", str(config.SAMPLE_RATE), "-f", "s16le", "-"]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        heard = False
        try:
            while data := process.stdout.read(config.AUDIO_CHUNK_SIZE * 2):
                heard = True
                yield np.frombuffer(data[:len(data) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0
            if process.wait() != 0 and not heard:
                errors.seek(0)
                raise RuntimeError(errors.read().decode(errors="ignore").strip()[:120] or "could not read the audio")
        finally:  # also when cancelled halfway
            process.kill()
            process.stdout.close()
            process.wait()


class AudioProcessor:
    """Speech to text for audio files and for the sound of video files."""

    supported_extensions = {".wav", ".mp3", ".m4a", ".ogg", ".mp4", ".mov", ".webm", ".avi", ".mkv"}

    def __init__(self, asr_service):
        self.asr_service = asr_service

    def process(self, file_path: str, progress_callback=None, is_cancelled=None) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        if path.suffix.lower() not in self.supported_extensions:
            raise ValueError(f"Unsupported audio or video file: {path.suffix}")

        has_audio, seconds = probe(path)
        if not has_audio:
            return ""

        session = self.asr_service.new_session()
        done = 0
        for chunk in read_audio(path):
            if is_cancelled and is_cancelled():
                session.cancel()
                return ""
            session.feed(chunk)
            done += len(chunk)
            if progress_callback and seconds:
                progress_callback(min(1.0, done / config.SAMPLE_RATE / seconds))
        return session.finish()
