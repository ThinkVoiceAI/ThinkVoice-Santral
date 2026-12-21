"""OpenAI Whisper large-v3, run locally (GPU). Model card: https://huggingface.co/openai/whisper-large-v3
Reference implementation: Hugging Face transformers (WhisperForConditionalGeneration), weights pinned to a revision.
language='tr', task='transcribe', no prompt.

Decoding follows the defaults of OpenAI's whisper package (transcribe()): beam search at temperature 0, and the
paper's safeguards against repetition loops and hallucinations (section 4.5): if a decoded window is too
repetitive (compression ratio) or too unlikely (average log-probability), it is decoded again with sampling at
the next temperature (0.2, 0.4, ... 1.0); a window with a high no-speech probability and a low log-probability is
left empty. transformers computes the compression ratio on token ids, so its threshold is 1.35 (the value in the
whisper-large-v3 model card), the counterpart of 2.4 on text in the whisper package. The previous window's text is
used as context for the next one in long audio (condition_on_prev_tokens), as in the whisper package.

Sampling makes the fallback random, so every segment is decoded on its own with the random seed reset to SEED:
a segment's transcript does not depend on the other segments or on their order. (GPU kernels can still make
reruns differ slightly.)

Audio: Whisper needs 16 kHz input, so the 8 kHz WAV is resampled to 16 kHz mono with ffmpeg, the same way
openai-whisper's load_audio() and the transformers ASR pipeline read files.
Segments of up to 30 s (one Whisper window) are decoded without timestamps (short-form). Longer segments (13 in
the set, up to 50 s) use transformers' sequential long-form algorithm, which predicts timestamp tokens to move from
one 30 s window to the next; the timestamps are dropped from the text.

WhisperRunner can be reused for other Whisper-architecture models, so that they run with exactly the same audio
processing and decoding.
"""
import os
import subprocess

import numpy as np

NAME = "whisper"
MODEL = "openai/whisper-large-v3"
REVISION = "06f233fe06e710322aca913c1bc4249a0d71fce1"
SAMPLE_RATE = 16000
MAX_SHORT_FORM = 30 * SAMPLE_RATE
DEVICE, DTYPE = "cuda", "float16"
SEED = 0
GENERATE = {
    "language": "tr",
    "task": "transcribe",
    "num_beams": 5,                                     # beam search at temperature 0 (sampling at higher ones)
    "temperature": (0.0, 0.2, 0.4, 0.6, 0.8, 1.0),      # fallback temperatures (whisper package default)
    "compression_ratio_threshold": 1.35,                # token-based; = 2.4 on text in the whisper package
    "logprob_threshold": -1.0,                          # whisper package default
    "no_speech_threshold": 0.6,                         # whisper package default
    "condition_on_prev_tokens": True,                   # long-form only; whisper package default
}


def whisper_params(revision):
    return {
        "library": "transformers",
        "revision": revision,
        "dtype": DTYPE,
        "attn_implementation": "sdpa",
        "resampling": "ffmpeg, 8 kHz -> 16 kHz mono s16le",
        "generate": dict(GENERATE),
        "seed": SEED,
        "batching": "none: each segment is decoded on its own, seed reset per segment",
        "short_form": "segments <= 30 s, no timestamps",
        "long_form": "segments > 30 s, sequential long-form decoding (timestamps removed from text)",
    }


PARAMS = whisper_params(REVISION)
WORKERS = 1
ENV = []


def load_audio(path):
    """openai-whisper's load_audio(): decode and resample with ffmpeg to 16 kHz mono float32."""
    cmd = ["ffmpeg", "-nostdin", "-threads", "0", "-i", path, "-f", "s16le", "-ac", "1",
           "-acodec", "pcm_s16le", "-ar", str(SAMPLE_RATE), "-"]
    out = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(out, np.int16).flatten().astype(np.float32) / 32768.0


class WhisperRunner:
    def __init__(self, model, revision, params):
        self.model_id, self.revision, self.params = model, revision, params
        self.model = self.processor = None

    def _load(self):
        if self.model is None:
            import torch
            from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
            if DEVICE == "cuda" and not torch.cuda.is_available():
                raise RuntimeError(f"{self.model_id}: a CUDA GPU is required")
            token = os.environ.get("HF_TOKEN") or None
            self.processor = AutoProcessor.from_pretrained(self.model_id, revision=self.revision, token=token)
            self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
                self.model_id, revision=self.revision, token=token, dtype=getattr(torch, DTYPE),
                attn_implementation="sdpa").to(DEVICE).eval()
            self.params["device"] = torch.cuda.get_device_name(0) if DEVICE == "cuda" else DEVICE

    def transcribe_one(self, audio):
        import torch
        self._load()
        long_form = len(audio) > MAX_SHORT_FORM
        if long_form:
            inputs = self.processor(audio, sampling_rate=SAMPLE_RATE, return_tensors="pt", truncation=False,
                                    padding="longest", return_attention_mask=True)
        else:
            inputs = self.processor(audio, sampling_rate=SAMPLE_RATE, return_tensors="pt", return_attention_mask=True)
        inputs = inputs.to(DEVICE, getattr(torch, DTYPE))
        torch.manual_seed(SEED)
        with torch.inference_mode():
            out = self.model.generate(**inputs, **GENERATE, return_timestamps=long_form)
        sequences = out["sequences"] if isinstance(out, dict) else out
        return self.processor.batch_decode(sequences, skip_special_tokens=True)[0].strip()

    def transcribe_batch(self, audio_paths):
        return [self.transcribe_one(load_audio(p)) for p in audio_paths]


_runner = WhisperRunner(MODEL, REVISION, PARAMS)


def transcribe_batch(audio_paths):
    return _runner.transcribe_batch(audio_paths)
