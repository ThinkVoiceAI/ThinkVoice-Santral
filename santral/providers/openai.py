"""OpenAI transcription API (GPT-Transcribe). Docs: https://developers.openai.com/api/docs/models/gpt-transcribe
API reference: POST /v1/audio/transcriptions

The 8 kHz WAV is uploaded as it is. For gpt-transcribe the docs say 'languages' replaces 'language'
(do not send both). No prompt, no keywords. chunking_strategy is left unset: each segment is transcribed
as a single block (segments are short).
"""
import os

import requests

NAME = "openai"
MODEL = "gpt-transcribe"
PARAMS = {
    "model": MODEL,
    "languages": ["tr"],
    "response_format": "json",  # default; plain text in 'text', no timestamps or speaker labels
    "temperature": 0,           # default
}
WORKERS = 8
ENV = ["OPENAI_API_KEY"]


def transcribe(audio_path):
    data = [(k + "[]", v) for k, vals in PARAMS.items() if isinstance(vals, list) for v in vals]
    data += [(k, str(v)) for k, v in PARAMS.items() if not isinstance(v, list)]
    with open(audio_path, "rb") as f:
        r = requests.post("https://api.openai.com/v1/audio/transcriptions", data=data, timeout=120,
                          headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                          files={"file": (os.path.basename(audio_path), f, "audio/wav")})
    r.raise_for_status()
    return r.json()["text"]
