"""Soniox async API. Docs: https://docs.soniox.com/stt/api-reference
No context (terms/text), no translation. Diarization and language identification are off (their defaults).
language_hints alone only biases automatic language detection; language_hints_strict=True restricts recognition to
the hinted language (Turkish). The docs describe this as best-effort, not a hard guarantee."""
import os
import time

import requests

NAME = "soniox"
MODEL = "stt-async-v6"
PARAMS = {
    "model": MODEL,
    "language_hints": ["tr"],
    "language_hints_strict": True,
    "enable_speaker_diarization": False,
    "enable_language_identification": False,
}
WORKERS = 8
ENV = ["SONIOX_API_KEY"]
BASE = "https://api.soniox.com/v1"


def transcribe(audio_path):
    h = {"Authorization": f"Bearer {os.environ['SONIOX_API_KEY']}"}
    with open(audio_path, "rb") as f:
        r = requests.post(f"{BASE}/files", headers=h, files={"file": (os.path.basename(audio_path), f, "audio/wav")}, timeout=120)
    r.raise_for_status()
    file_id = r.json()["id"]
    try:
        r = requests.post(f"{BASE}/transcriptions", headers=h, json={**PARAMS, "file_id": file_id}, timeout=60)
        r.raise_for_status()
        tid = r.json()["id"]
        try:
            while True:
                status = requests.get(f"{BASE}/transcriptions/{tid}", headers=h, timeout=60).json()
                if status["status"] == "completed":
                    break
                if status["status"] == "error":
                    raise RuntimeError(status.get("error_message"))
                time.sleep(1)
            tokens = requests.get(f"{BASE}/transcriptions/{tid}/transcript", headers=h, timeout=60).json()["tokens"]
            return "".join(t["text"] for t in tokens).strip()
        finally:
            requests.delete(f"{BASE}/transcriptions/{tid}", headers=h, timeout=60)
    finally:
        requests.delete(f"{BASE}/files/{file_id}", headers=h, timeout=60)
