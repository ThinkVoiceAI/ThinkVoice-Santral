"""Google Gemini Transcribe. Docs: https://aistudio.google.com/docs/models/gemini-transcribe-1
Recorded-audio transcription goes through the Interactions API (POST /v1beta/interactions).

The 8 kHz WAV is sent inline (base64, audio/wav) as it is. Language fixed to tr-TR (an empty list would mean
automatic detection). mode='verbatim' is the default; 'smart' transcription (removes disfluencies, rewrites
formatting) is off. No custom_vocabulary. Timestamps and diarization are only available in verbatim mode when
requested, so they are off.
"""
import base64
import os

import requests

NAME = "gemini"
MODEL = "gemini-transcribe-1"
PARAMS = {
    "model": MODEL,
    "generation_config": {
        "transcription_config": {
            "language_codes": ["tr-TR"],
            "mode": "verbatim",  # default; smart transcription off
        },
    },
}
WORKERS = 8
ENV = ["GEMINI_API_KEY"]


def transcribe(audio_path):
    with open(audio_path, "rb") as f:
        audio = base64.b64encode(f.read()).decode()
    body = {**PARAMS, "input": [{"type": "audio", "data": audio, "mime_type": "audio/wav"}]}
    r = requests.post("https://generativelanguage.googleapis.com/v1beta/interactions", json=body, timeout=180,
                      headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    r.raise_for_status()
    j = r.json()
    if j.get("status") != "completed":
        raise RuntimeError(f"interaction status: {j.get('status')}")
    return " ".join(c["text"] for step in j.get("steps", []) if step.get("type") == "model_output"
                    for c in step.get("content", []) if c.get("type") == "text")
