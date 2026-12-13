"""
ABC Hospital Voice Receptionist
================================
Fully voice-interactive: the receptionist speaks every response via gTTS,
and captures every patient reply through the microphone → Groq Whisper.

Dependencies (all already installed):
  groq, gTTS, sounddevice, soundfile, python-dotenv, SpeechRecognition,
  langchain-groq, langgraph
"""

import os
import sys
import time
import ctypes
import tempfile
import threading
import numpy as np

# Force UTF-8 output on Windows so emoji/Unicode prints without crashing
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import sounddevice as sd
import soundfile as sf
from gtts import gTTS
from groq import Groq
from dotenv import load_dotenv

from database import initialize_database
from agent import chat_turn

load_dotenv()
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# ── Audio constants ──────────────────────────────────────────────────────────
SAMPLE_RATE     = 16_000   # Hz – Whisper prefers 16 kHz
CHANNELS        = 1
SILENCE_RMS     = 300      # amplitude threshold for "quiet"
SILENCE_SECS    = 1.5      # seconds of silence → end of utterance
MAX_RECORD_SECS = 25       # hard cap per turn


# ── Blocking MP3 playback via Windows MCI (no external library needed) ───────
def _mci(command: str):
    """Send a single MCI command string; raise on error."""
    _winmm = ctypes.windll.winmm
    buf = ctypes.create_unicode_buffer(256)
    rc = _winmm.mciSendStringW(command, buf, 255, 0)
    if rc:
        _winmm.mciGetErrorStringW(rc, buf, 255)
        raise RuntimeError(f"MCI error {rc}: {buf.value}")
    return buf.value


def _play_mp3_blocking(path: str):
    """Open, play, and close an MP3 via Windows MCI – blocks until done."""
    abs_path = os.path.abspath(path).replace("/", "\\")
    alias = "hosp_tts"
    try:
        _mci(f'open "{abs_path}" type mpegvideo alias {alias}')
        _mci(f"play {alias} wait")   # 'wait' makes it synchronous
    finally:
        try:
            _mci(f"close {alias}")
        except Exception:
            pass


# ── Text-to-speech ───────────────────────────────────────────────────────────
def speak(text: str):
    """Convert *text* to speech, print it, and play it (blocking)."""
    print(f"\n  🏥  Receptionist: {text}\n")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
            tmp = f.name
        gTTS(text=text, lang="en").save(tmp)
        _play_mp3_blocking(tmp)
    except Exception as exc:
        print(f"  [TTS error: {exc}]")
    finally:
        if tmp:
            # Small delay before deletion so MCI fully releases the file handle
            time.sleep(0.1)
            try:
                os.remove(tmp)
            except OSError:
                pass


# ── Microphone recording via sounddevice ─────────────────────────────────────
def _rms(chunk: np.ndarray) -> float:
    return float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))


def _record_until_silence() -> np.ndarray:
    """
    Record from the default microphone until SILENCE_SECS of quiet,
    or until MAX_RECORD_SECS, whichever comes first.
    Returns a 1-D int16 numpy array at SAMPLE_RATE.
    """
    frames = []
    silent_chunks = 0
    chunk_size = int(SAMPLE_RATE * 0.1)          # 100 ms per chunk
    silence_limit = int(SILENCE_SECS / 0.1)      # number of quiet chunks
    max_chunks = int(MAX_RECORD_SECS / 0.1)
    spoken = False  # did we detect any speech yet?

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS,
                        dtype="int16", blocksize=chunk_size) as stream:
        for _ in range(max_chunks):
            chunk, _ = stream.read(chunk_size)
            chunk = chunk.flatten()
            frames.append(chunk)
            rms = _rms(chunk)
            if rms > SILENCE_RMS:
                spoken = True
                silent_chunks = 0
            else:
                if spoken:          # only count silence AFTER speech began
                    silent_chunks += 1
                if silent_chunks >= silence_limit:
                    break

    return np.concatenate(frames)


def listen_and_transcribe() -> str:
    """
    Record one utterance from the microphone, transcribe via Groq Whisper,
    and return the text.  Returns "" if nothing was picked up.
    """
    print("  🎤  Listening…  (speak now, pause when done)")

    audio = _record_until_silence()

    # Spinner while Whisper processes
    stop_evt = threading.Event()

    def spinner():
        frames = ["⠋", "⠙", "⠸", "⠴", "⠦", "⠇"]
        i = 0
        while not stop_evt.is_set():
            print(f"\r      Transcribing {frames[i % 6]}", end="", flush=True)
            i += 1
            time.sleep(0.1)
        print("\r" + " " * 30 + "\r", end="", flush=True)

    t = threading.Thread(target=spinner, daemon=True)
    t.start()

    wav_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            wav_path = f.name
        sf.write(wav_path, audio, SAMPLE_RATE, subtype="PCM_16")

        with open(wav_path, "rb") as fobj:
            result = groq_client.audio.transcriptions.create(
                file=(os.path.basename(wav_path), fobj.read()),
                model="whisper-large-v3-turbo",
                response_format="text",
            )
        return str(result).strip()
    except Exception as exc:
        print(f"\n  [Transcription error: {exc}]")
        return ""
    finally:
        stop_evt.set()
        t.join()
        if wav_path:
            try:
                os.remove(wav_path)
            except OSError:
                pass


# ── Main conversation loop ────────────────────────────────────────────────────
def main():
    if not os.getenv("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY is missing – add it to your .env file.")

    initialize_database()

    print("=" * 60)
    print("  ABC HOSPITAL  –  Voice Receptionist")
    print("  Speak naturally after the 🎤 prompt.")
    print("  Say 'quit', 'exit', or 'goodbye' to end the call.")
    print("=" * 60)

    state: dict = {}
    speak("Hello! Welcome to ABC Hospital. I am your virtual receptionist. How can I help you today?")

    consecutive_failures = 0

    while True:
        try:
            user_text = listen_and_transcribe()

            if not user_text:
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    speak("I'm having trouble hearing you. Please check your microphone. Goodbye!")
                    break
                speak("Sorry, I did not catch that. Could you please repeat?")
                continue

            consecutive_failures = 0
            print(f"  👤  You said: {user_text}")

            # Exit intent check
            lower = user_text.lower()
            if any(kw in lower for kw in ("quit", "exit", "goodbye", "bye", "stop", "end call")):
                speak("Thank you for contacting ABC Hospital. Have a wonderful day. Goodbye!")
                break

            state = chat_turn(user_text, state)
            response = state.get("response") or "How else may I help you?"
            speak(response)

            if state.get("booking_id"):
                print(f"\n  ✅  Booking confirmed — ID #{state['booking_id']}")
                # Offer another booking; fresh state next turn
                state = {}

        except KeyboardInterrupt:
            print()
            speak("Thank you for contacting ABC Hospital. Goodbye!")
            break

        except Exception as exc:
            print(f"  [Error: {exc}]")
            speak("Sorry, something went wrong on my end. Please try again.")


if __name__ == "__main__":
    main()
