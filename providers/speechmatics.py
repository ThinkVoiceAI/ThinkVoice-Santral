"""Speechmatics batch API. Docs: https://docs.speechmatics.com/api-ref/batch/create-a-new-job

The 8 kHz WAV is uploaded as it is. operating_point='enhanced', language='tr'. No additional_vocab,
punctuation_overrides or replacements. Diarization off, so the plain-text transcript has no speaker labels.
The job is deleted after the transcript has been read.
"""
import json
import os
import time

import requests

NAME = "speechmatics"
MODEL = "enhanced"
PARAMS = {
    "type": "transcription",
    "transcription_config": {
        "language": "tr",
        "operating_point": MODEL,
        "diarization": "none",                                       # default
        "enable_entities": False,
        "transcript_filtering_config": {"remove_disfluencies": False},  # default: disfluencies are kept
    },
}
WORKERS = 8
ENV = ["SPEECHMATICS_API_KEY"]
BASE = "https://eu1.asr.api.speechmatics.com/v2"


def transcribe(audio_path):
    h = {"Authorization": f"Bearer {os.environ['SPEECHMATICS_API_KEY']}"}
    with open(audio_path, "rb") as f:
        r = requests.post(f"{BASE}/jobs", headers=h, data={"config": json.dumps(PARAMS)}, timeout=120,
                          files={"data_file": (os.path.basename(audio_path), f, "audio/wav")})
    r.raise_for_status()
    job_id = r.json()["id"]
    try:
        while True:
            r = requests.get(f"{BASE}/jobs/{job_id}", headers=h, timeout=60)
            r.raise_for_status()
            status = r.json()["job"]["status"]
            if status == "done":
                break
            if status != "running":
                raise RuntimeError(f"job status: {status}")
            time.sleep(2)
        r = requests.get(f"{BASE}/jobs/{job_id}/transcript", params={"format": "txt"}, headers=h, timeout=60)
        r.raise_for_status()
        return r.content.decode("utf-8")  # the response has no charset; requests would guess latin-1
    finally:
        requests.delete(f"{BASE}/jobs/{job_id}", headers=h, params={"force": "true"}, timeout=60)
