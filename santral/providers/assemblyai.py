"""AssemblyAI pre-recorded API. Docs: https://www.assemblyai.com/docs/pre-recorded-audio/supported-languages
Model selection: https://www.assemblyai.com/docs/pre-recorded-audio/select-the-speech-model

The 8 kHz WAV is uploaded as it is. language_code='tr', no language detection. Only assemblyai-stt-3-7 is
listed in speech_models (no 'universal-2'), and the result is rejected if another model was used, so there is
no fallback. No prompt, keyterms or custom spelling. The boolean values below are the provider defaults,
checked against the settings the API echoes back; temperature is left unset (the API echoes null).
The transcript (and the uploaded file) is deleted after it has been read.
"""
import os
import time

import requests

NAME = "assemblyai"
MODEL = "assemblyai-stt-3-7"
PARAMS = {
    "speech_models": [MODEL],
    "language_code": "tr",
    "language_detection": False,
    "punctuate": True,           # default
    "format_text": True,         # default
    "disfluencies": True,        # default for assemblyai-stt-3-7: filler words are transcribed
    "filter_profanity": False,   # default
    "speaker_labels": False,     # default
    "remove_audio_tags": "all",  # default: no inline annotations such as [laughter] in the text
}
WORKERS = 8
ENV = ["ASSEMBLYAI_API_KEY"]
BASE = "https://api.assemblyai.com/v2"


def _get(url, headers):
    while True:
        r = requests.get(url, headers=headers, timeout=60)
        if r.status_code == 429:  # rate limit on polling
            time.sleep(float(r.headers.get("Retry-After", 5)))
            continue
        r.raise_for_status()
        return r.json()


def transcribe(audio_path):
    h = {"authorization": os.environ["ASSEMBLYAI_API_KEY"]}
    with open(audio_path, "rb") as f:
        r = requests.post(f"{BASE}/upload", headers={**h, "Content-Type": "application/octet-stream"}, data=f, timeout=120)
    r.raise_for_status()
    r = requests.post(f"{BASE}/transcript", headers=h, json={**PARAMS, "audio_url": r.json()["upload_url"]}, timeout=60)
    r.raise_for_status()
    tid = r.json()["id"]
    try:
        while True:
            j = _get(f"{BASE}/transcript/{tid}", h)
            if j["status"] == "completed":
                break
            if j["status"] == "error":
                raise RuntimeError(j.get("error"))
            time.sleep(2)
        if j.get("speech_model_used") != MODEL:
            raise RuntimeError(f"fallback model used: {j.get('speech_model_used')}")
        return j.get("text") or ""
    finally:
        requests.delete(f"{BASE}/transcript/{tid}", headers=h, timeout=60)  # also deletes the uploaded file
