"""Deepgram pre-recorded API. Docs: https://developers.deepgram.com/reference/speech-to-text/listen-pre-recorded
No keyterm, replace or redact; no language detection. Every 'false' below is the documented default, written out
so the run record is complete (numerals and filler_words are not offered for Turkish)."""
import os

import requests

NAME = "deepgram"
MODEL = "nova-3"
PARAMS = {
    "model": MODEL,
    "language": "tr",
    "punctuate": "true",
    "smart_format": "false",
    "numerals": "false",
    "filler_words": "false",
    "profanity_filter": "false",
    "dictation": "false",
    "measurements": "false",
    "diarize": "false",
}
WORKERS = 8
ENV = ["DEEPGRAM_API_KEY"]


def transcribe(audio_path):
    with open(audio_path, "rb") as f:
        r = requests.post("https://api.deepgram.com/v1/listen", params=PARAMS, data=f, timeout=120,
                          headers={"Authorization": f"Token {os.environ['DEEPGRAM_API_KEY']}", "Content-Type": "audio/wav"})
    r.raise_for_status()
    return r.json()["results"]["channels"][0]["alternatives"][0]["transcript"]
