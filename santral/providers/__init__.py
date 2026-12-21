"""Registry of ASR systems. Each provider module defines:

    NAME     system name used on the command line and as the results folder
    MODEL    model identifier sent to the API / loaded locally
    PARAMS   every request option that can change the output (recorded in results/<NAME>/run_info.json)
    WORKERS  number of parallel requests (1 for local models)
    ENV      environment variables the provider needs
    transcribe(audio_path) -> str               one segment
    transcribe_batch(audio_paths) -> list[str]  optional; used instead of transcribe() when defined (local models)

Shared rules for all systems: language fixed to Turkish, no custom vocabulary, no prompts, no post-editing.
The 8 kHz WAV files are sent as they are unless an API requires another format (then convert inside the provider).
"""
import importlib

SYSTEMS = ["deepgram", "soniox", "elevenlabs", "openai", "gemini", "assemblyai", "speechmatics",
           "whisper"]


def get(name):
    if name not in SYSTEMS:
        raise ValueError(f"unknown system '{name}'; choose from: {', '.join(SYSTEMS)}")
    return importlib.import_module(f"santral.providers.{name}")
