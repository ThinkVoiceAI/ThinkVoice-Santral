"""ElevenLabs Speech-to-Text (Scribe v3). Docs: https://elevenlabs.io/docs/overview/models#scribe-v3
API reference: https://elevenlabs.io/docs/api-reference/speech-to-text/convert

Batch endpoint POST /v1/speech-to-text, the 8 kHz WAV is uploaded as it is.
Audio event tags ('(laughter)') and diarization are off; no keyterms, no transcript_edit.
Not set (provider default, not documented): numbers_format, temperature, seed. Word timestamps are returned
only in the 'words' field, never in 'text'.
"""
import os

import requests

NAME = "elevenlabs"
MODEL = "scribe_v3"
PARAMS = {
    "model_id": MODEL,
    "language_code": "tr",
    "tag_audio_events": False,   # no '(laughter)' etc. in the text
    "diarize": False,            # no speaker labels
    "no_verbatim": False,        # default: keep filler words and false starts
    "use_multi_channel": False,  # default
}
WORKERS = 8
ENV = ["ELEVENLABS_API_KEY"]


def transcribe(audio_path):
    data = {k: str(v).lower() if isinstance(v, bool) else v for k, v in PARAMS.items()}
    with open(audio_path, "rb") as f:
        r = requests.post("https://api.elevenlabs.io/v1/speech-to-text", data=data, timeout=120,
                          headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                          files={"file": (os.path.basename(audio_path), f, "audio/wav")})
    r.raise_for_status()
    return r.json()["text"]
