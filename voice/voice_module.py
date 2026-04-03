"""
Voice Module — STT + TTS using Sarvam AI
STT: Sarvam AI saarika:v2  — purpose-built for Indian languages (Hindi, Marathi, Tamil, Hinglish)
TTS: Sarvam AI bulbul:v1   — natural neural voices for Hindi and Marathi
Fallback STT: faster-whisper (local, if SARVAM_API_KEY not set or API fails)
Fallback TTS: edge-tts / gTTS (if SARVAM_API_KEY not set or API fails)
"""

import asyncio
import base64
import io
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Optional, Tuple

import requests

logger = logging.getLogger(__name__)

# ─── Sarvam AI config ─────────────────────────────────────────────────────────
SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"

# Sarvam language codes (BCP-47 format)
SARVAM_LANG_MAP = {
    "ENGLISH": "en-IN",
    "HINDI":   "hi-IN",
    "MARATHI": "mr-IN",
    "TAMIL":   "ta-IN",
}

# Sarvam TTS speakers per language (natural Indian voices)
SARVAM_TTS_SPEAKERS = {
    "ENGLISH": "meera",   # Indian English female
    "HINDI":   "meera",   # Hindi female
    "MARATHI": "meera",   # Marathi female
    "TAMIL":   "meera",   # Tamil female
}

# ─── Fallback: Whisper language codes ─────────────────────────────────────────
WHISPER_LANG_MAP = {
    "ENGLISH": "en",
    "HINDI":   "hi",
    "MARATHI": "mr",   # Force Marathi — auto-detect confuses with Urdu
    "TAMIL":   "ta",
}

# ─── Fallback: edge-tts voice mappings ────────────────────────────────────────
TTS_VOICES = {
    "ENGLISH": "en-IN-NeerjaNeural",
    "HINDI":   "hi-IN-SwaraNeural",
    "MARATHI": "mr-IN-AarohiNeural",
    "TAMIL":   "ta-IN-PallaviNeural",
}

# gTTS language codes
GTTS_LANG_MAP = {
    "MARATHI": "mr",
    "HINDI":   "hi",
    "TAMIL":   "ta",
    "ENGLISH": "en",
}

PREFER_GTTS = {"MARATHI"}

WHISPER_MODEL_SIZE = "base"
WHISPER_COMPUTE    = "int8"


def clean_for_tts(text: str) -> str:
    """
    Strip markdown and special symbols so TTS reads naturally.
    Removes: bold/italic asterisks, headers, bullets, numbered lists,
    backticks, brackets, handoff markers.
    """
    text = text.replace("[HANDOFF_TRIGGER]", "")
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", text)
    text = re.sub(r"_{1,3}(.*?)_{1,3}", r"\1", text)
    text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"`+([^`]*)`+", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


# ─────────────────────────────────────────────────────────────────────────────
# STT
# ─────────────────────────────────────────────────────────────────────────────

class SpeechToText:
    """
    Sarvam AI-powered STT.
    Primary: Sarvam saarika:v2 (cloud API — excellent Hinglish / Marathi / Hindi)
    Fallback: faster-whisper (local — used if SARVAM_API_KEY not set or API fails)
    """

    def __init__(self, model_size: str = WHISPER_MODEL_SIZE):
        self.model_size = model_size
        self._whisper_model = None
        self._sarvam_key = os.getenv("SARVAM_API_KEY", "")

    # ── Sarvam STT ────────────────────────────────────────────────────────────

    def _transcribe_sarvam(
        self,
        audio_bytes: bytes,
        audio_format: str,
        locked_language: str,
    ) -> Tuple[str, str]:
        """
        Call Sarvam saarika:v2 for transcription.
        Returns (transcript_text, language_code).
        Raises on failure so caller can fall back to Whisper.
        """
        lang_code = SARVAM_LANG_MAP.get(locked_language, "hi-IN")

        # Sarvam accepts WAV/MP3/OGG/WEBM — map format names
        mime_map = {
            "wav":  "audio/wav",
            "mp3":  "audio/mp3",
            "ogg":  "audio/ogg",
            "webm": "audio/webm",
            "m4a":  "audio/mp4",
        }
        mime_type = mime_map.get(audio_format.lower(), "audio/wav")

        response = requests.post(
            SARVAM_STT_URL,
            headers={"api-subscription-key": self._sarvam_key},
            files={"file": (f"audio.{audio_format}", audio_bytes, mime_type)},
            data={
                "language_code":    lang_code,
                "model":            "saarika:v2",
                "with_timestamps":  "false",
            },
            timeout=15,
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Sarvam STT error {response.status_code}: {response.text[:200]}"
            )

        data = response.json()
        transcript = data.get("transcript", "").strip()
        # Sarvam returns language_code like "hi-IN" — map back to our keys
        detected_raw = data.get("language_code", lang_code)
        detected = detected_raw.split("-")[0].upper()
        # Map iso code back to our convention
        iso_to_lang = {"EN": "ENGLISH", "HI": "HINDI", "MR": "MARATHI", "TA": "TAMIL"}
        detected = iso_to_lang.get(detected, "ENGLISH")

        logger.info(
            f"Sarvam STT: '{transcript[:80]}' (lang={detected_raw})"
        )
        return transcript, detected

    # ── Whisper fallback ──────────────────────────────────────────────────────

    def _load_whisper(self):
        if self._whisper_model is not None:
            return
        try:
            from faster_whisper import WhisperModel
            import torch

            device  = "cuda" if torch.cuda.is_available() else "cpu"
            compute = WHISPER_COMPUTE if device == "cuda" else "float32"

            logger.info(f"Loading Whisper '{self.model_size}' on {device} ({compute})…")
            self._whisper_model = WhisperModel(
                self.model_size, device=device, compute_type=compute
            )
            logger.info("Whisper model loaded.")
        except ImportError:
            logger.error("faster-whisper not installed. Run: pip install faster-whisper")
            raise

    def _transcribe_whisper(
        self,
        audio_bytes: bytes,
        audio_format: str,
        locked_language: str,
    ) -> Tuple[str, str]:
        self._load_whisper()

        whisper_lang = WHISPER_LANG_MAP.get(locked_language)

        with tempfile.NamedTemporaryFile(suffix=f".{audio_format}", delete=False) as f:
            f.write(audio_bytes)
            tmp_path = f.name

        try:
            segments, info = self._whisper_model.transcribe(
                tmp_path,
                beam_size=5,
                task="transcribe",
                language=whisper_lang,
                initial_prompt=(
                    "This audio may contain Hindi, Marathi, or Hinglish. "
                    "Do NOT translate. Keep original language."
                ),
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )
            text = " ".join(seg.text.strip() for seg in segments).strip()
            detected_lang = info.language.upper() if info.language else "ENGLISH"
            logger.info(f"Whisper STT: '{text}' (lang={detected_lang})")
            return text, detected_lang
        finally:
            os.unlink(tmp_path)

    # ── Public API ────────────────────────────────────────────────────────────

    def transcribe(
        self,
        audio_bytes: bytes,
        audio_format: str = "wav",
        locked_language: str = None,
    ) -> Tuple[str, str]:
        """
        Transcribe audio bytes to text.
        Uses Sarvam AI if SARVAM_API_KEY is set, falls back to Whisper.

        Returns:
            (transcript: str, detected_language: str)
        """
        locked_language = locked_language or "ENGLISH"

        # ── Primary: Sarvam AI ─────────────────────────────────────────────
        if self._sarvam_key:
            try:
                return self._transcribe_sarvam(audio_bytes, audio_format, locked_language)
            except Exception as e:
                logger.warning(f"Sarvam STT failed: {e}. Falling back to Whisper.")

        # ── Fallback: faster-whisper ───────────────────────────────────────
        try:
            return self._transcribe_whisper(audio_bytes, audio_format, locked_language)
        except Exception as e:
            logger.error(f"Whisper STT also failed: {e}")
            return "", locked_language

    def transcribe_file(self, file_path: str) -> Tuple[str, str]:
        """Transcribe from a file path directly."""
        with open(file_path, "rb") as f:
            audio_bytes = f.read()
        ext = Path(file_path).suffix.lstrip(".")
        return self.transcribe(audio_bytes, ext)


# ─────────────────────────────────────────────────────────────────────────────
# TTS
# ─────────────────────────────────────────────────────────────────────────────

class TextToSpeech:
    """
    Sarvam AI-powered TTS.
    Primary: Sarvam bulbul:v1 (cloud API — natural Hindi/Marathi/Tamil neural voices)
    Fallback: edge-tts → gTTS → pyttsx3 (in that order)
    """

    def __init__(self):
        self._sarvam_key    = os.getenv("SARVAM_API_KEY", "")
        self._edge_available = None

    # ── Sarvam TTS ────────────────────────────────────────────────────────────

    def _synthesize_sarvam(self, text: str, language: str) -> Optional[bytes]:
        """
        Call Sarvam bulbul:v1 for TTS.
        Returns raw WAV/MP3 bytes, or None on failure.
        """
        lang_code = SARVAM_LANG_MAP.get(language, "hi-IN")
        speaker   = SARVAM_TTS_SPEAKERS.get(language, "meera")

        try:
            response = requests.post(
                SARVAM_TTS_URL,
                headers={
                    "api-subscription-key": self._sarvam_key,
                    "Content-Type": "application/json",
                },
                json={
                    "inputs":               [text],
                    "target_language_code": lang_code,
                    "speaker":              speaker,
                    "model":                "bulbul:v1",
                    "pitch":                0,
                    "pace":                 1.0,
                    "loudness":             1.5,
                    "speech_sample_rate":   22050,
                    "enable_preprocessing": True,
                    "eng_interpolation_wt": 123,
                },
                timeout=15,
            )

            if response.status_code != 200:
                logger.warning(
                    f"Sarvam TTS error {response.status_code}: {response.text[:200]}"
                )
                return None

            data = response.json()
            audios = data.get("audios", [])
            if not audios:
                logger.warning("Sarvam TTS: empty 'audios' list in response")
                return None

            audio_bytes = base64.b64decode(audios[0])
            logger.info(
                f"Sarvam TTS: lang={language} ({lang_code}), "
                f"speaker={speaker}, chars={len(text)}"
            )
            return audio_bytes

        except Exception as e:
            logger.warning(f"Sarvam TTS exception: {e}")
            return None

    # ── Fallback: edge-tts ────────────────────────────────────────────────────

    def _check_edge_tts(self) -> bool:
        if self._edge_available is None:
            try:
                import edge_tts
                self._edge_available = True
            except ImportError:
                self._edge_available = False
        return self._edge_available

    async def _synthesize_edge_async(self, text: str, voice: str) -> bytes:
        import edge_tts
        communicate   = edge_tts.Communicate(text, voice)
        audio_chunks  = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        return b"".join(audio_chunks)

    def _synthesize_edge(self, text: str, language: str) -> Optional[bytes]:
        voice = TTS_VOICES.get(language, TTS_VOICES["ENGLISH"])
        if not self._check_edge_tts():
            return None
        try:
            loop  = asyncio.new_event_loop()
            audio = loop.run_until_complete(self._synthesize_edge_async(text, voice))
            loop.close()
            logger.info(f"TTS (edge-tts fallback): lang={language}, voice={voice}")
            return audio
        except Exception as e:
            logger.warning(f"edge-tts failed: {e}")
            return None

    # ── Fallback: gTTS ────────────────────────────────────────────────────────

    def _synthesize_gtts(self, text: str, language: str) -> Optional[bytes]:
        try:
            from gtts import gTTS
            lang_code = GTTS_LANG_MAP.get(language, "en")
            tts = gTTS(text=text, lang=lang_code, slow=False)
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            logger.info(f"TTS (gTTS fallback): lang={language} ({lang_code})")
            return buf.read()
        except Exception as e:
            logger.warning(f"gTTS failed: {e}")
            return None

    # ── Fallback: pyttsx3 (offline) ───────────────────────────────────────────

    def _synthesize_pyttsx3(self, text: str) -> Optional[bytes]:
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 160)
            engine.setProperty("volume", 0.9)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                tmp_path = f.name
            engine.save_to_file(text, tmp_path)
            engine.runAndWait()
            with open(tmp_path, "rb") as f:
                audio = f.read()
            os.unlink(tmp_path)
            logger.info("TTS (pyttsx3 fallback) succeeded.")
            return audio
        except Exception as e:
            logger.error(f"pyttsx3 TTS failed: {e}")
            return None

    # ── Public API ────────────────────────────────────────────────────────────

    def synthesize(self, text: str, language: str = "ENGLISH") -> Optional[bytes]:
        """
        Convert text to speech audio bytes (WAV/MP3).

        Priority:
          1. Sarvam AI bulbul:v1  (if SARVAM_API_KEY set)
          2. edge-tts              (Microsoft neural voices, free)
          3. gTTS                  (Google TTS, better Marathi quality than edge-tts)
          4. pyttsx3               (offline fallback)

        Returns:
            Audio bytes (WAV or MP3), or None if all engines fail.
        """
        clean_text = clean_for_tts(text)
        if not clean_text:
            return None

        # ── 1. Sarvam AI (primary) ─────────────────────────────────────────
        if self._sarvam_key:
            audio = self._synthesize_sarvam(clean_text, language)
            if audio:
                return audio
            logger.warning("Sarvam TTS failed — trying edge-tts fallback.")

        # ── 2. edge-tts (fallback) ─────────────────────────────────────────
        audio = self._synthesize_edge(clean_text, language)
        if audio:
            return audio

        # ── 3. gTTS (fallback for Marathi / Indian languages) ──────────────
        if language in PREFER_GTTS:
            audio = self._synthesize_gtts(clean_text, language)
            if audio:
                return audio

        # ── 4. pyttsx3 (offline last resort) ──────────────────────────────
        return self._synthesize_pyttsx3(clean_text)


# ─────────────────────────────────────────────────────────────────────────────
# Singletons
# ─────────────────────────────────────────────────────────────────────────────

_stt_instance: Optional[SpeechToText] = None
_tts_instance: Optional[TextToSpeech] = None


def get_stt() -> SpeechToText:
    global _stt_instance
    if _stt_instance is None:
        _stt_instance = SpeechToText()
    return _stt_instance


def get_tts() -> TextToSpeech:
    global _tts_instance
    if _tts_instance is None:
        _tts_instance = TextToSpeech()
    return _tts_instance
