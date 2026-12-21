"""Load the evaluation segments.

By default the dataset is downloaded from the Hugging Face Hub as plain files (no audio decoding dependencies).
Set DATA_DIR to use a local copy instead (a folder that contains data/test/metadata.jsonl and data/test/audio/).
Settings and keys are read from the environment or from a .env file in the repository root (see .env.example).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # repository root
SPLIT_DIR = os.path.join("data", "test")


def load_env(path=os.path.join(ROOT, ".env")):
    """Read KEY=VALUE lines from .env; variables already set in the environment win."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def dataset_dir():
    local = os.environ.get("DATA_DIR")
    if local:
        return os.path.abspath(os.path.expanduser(local))
    from huggingface_hub import snapshot_download
    repo = os.environ.get("DATASET_REPO", "ThinkVoiceAI/ThinkVoice-Santral")
    return snapshot_download(repo, repo_type="dataset", token=os.environ.get("HF_TOKEN") or None)


def load_segments():
    """List of segment dicts in dataset order; each has an absolute 'audio_path' and the reference 'text'."""
    load_env()
    root = dataset_dir()
    split = os.path.join(root, SPLIT_DIR)
    segments = []
    with open(os.path.join(split, "metadata.jsonl"), encoding="utf-8") as f:
        for line in f:
            if line.strip():
                seg = json.loads(line)
                seg["audio_path"] = os.path.join(split, seg["file_name"])
                segments.append(seg)
    return segments
