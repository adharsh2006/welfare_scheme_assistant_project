import os
from pathlib import Path
from typing import Any, Dict, Optional


class SpeechEngine:
    """
    Optional Whisper STT and Tamil TTS engine.
    Gracefully reports availability if optional audio libraries are not installed.
    """

    def __init__(self):
        self.stt_backend = os.getenv("STT_BACKEND", "disabled")
        self.tts_backend = os.getenv("TTS_BACKEND", "disabled")

    def status(self) -> Dict[str, Any]:
        return {
            "stt_backend": self.stt_backend,
            "tts_backend": self.tts_backend,
            "stt_available": self.stt_backend != "disabled",
            "tts_available": self.tts_backend != "disabled",
        }

    def transcribe_audio(self, audio_path: Path, language: Optional[str] = None) -> Dict[str, Any]:
        if self.stt_backend == "whisper":
            try:
                import whisper  # type: ignore
                model = whisper.load_model("base")
                res = model.transcribe(str(audio_path), language=language)
                return {
                    "success": True,
                    "text": res.get("text", "").strip(),
                    "language": res.get("language", language or "en"),
                }
            except ImportError:
                pass
        return {
            "success": False,
            "text": "",
            "error": "Whisper STT is not enabled in this CPU environment. Use text input or set STT_BACKEND=whisper on GPU.",
        }

    def synthesize_speech(self, text: str, language: str = "ta", output_path: Optional[Path] = None) -> Dict[str, Any]:
        if self.tts_backend == "gtts":
            try:
                from gtts import gTTS  # type: ignore
                out = output_path or Path("data/uploads/tts_output.mp3")
                out.parent.mkdir(parents=True, exist_ok=True)
                tts = gTTS(text=text, lang="ta" if language == "ta" else "en")
                tts.save(str(out))
                return {"success": True, "audio_path": str(out)}
            except ImportError:
                pass
        return {
            "success": False,
            "error": "Tamil/English TTS is not enabled in this environment. Set TTS_BACKEND=gtts with gTTS installed.",
        }
