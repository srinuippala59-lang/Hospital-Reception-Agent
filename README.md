# Voice-Enabled Hospital Receptionist (Simple Groq + LangGraph)

A beginner-friendly Python prototype that can:
- Accept typed input or microphone speech.
- Use Groq Whisper for speech-to-text.
- Use Groq `openai/gpt-oss-20b` through LangChain to extract patient intent and booking details.
- Use LangGraph to control the conversation workflow.
- Search doctor schedules and book appointments in SQLite.
- Send an email confirmation through SMTP.
- Speak responses using gTTS.

## Requirements
- Python 3.11+
- A Groq API key
- Microphone for voice input
- Internet access for Groq, Whisper and gTTS
- Optional Gmail App Password for email delivery

## Setup

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

If PyAudio installation fails on Windows, use a compatible wheel for your Python version or install the required PortAudio/PyAudio build dependencies.

Copy `.env.example` to `.env` and fill in your Groq API key and SMTP credentials.

## Run

```bash
python app.py
```

The database is created and seeded automatically on first run. You can type messages or press Enter to speak into the microphone.

## Sample doctors
- Dr. Rajesh Kumar — Cardiology
- Dr. Ananya Sharma — General Medicine
- Dr. Priya Reddy — Pediatrics

Schedules and time slots are sample data in `database.py`. Edit them to match your demo.

## Notes and limitations
- This is a learning/demo prototype, not a production hospital system.
- The sample doctor schedules are not real hospital availability.
- Date extraction depends on the LLM. For reliable booking, review the interpreted date and time with the patient before confirmation.
- Email delivery requires valid SMTP settings. If email is not configured, the booking can still be stored but the email step reports an error.
- The prototype uses a simple microphone turn-taking loop, not full-duplex streaming.
- gTTS requires internet. On Linux, install `mpg123` for playback; on macOS it uses `afplay`; on Windows it uses the default audio player.
- Add authentication, privacy controls, audit logging, emergency escalation, and stronger validation before handling real patient data.
- Do not use real patient data in this demo.
