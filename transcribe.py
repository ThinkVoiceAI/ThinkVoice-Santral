"""Transcribe the evaluation set with one or more ASR systems.

    python transcribe.py deepgram soniox          # all segments
    python transcribe.py gemini --limit 5         # quick test on the first 5 segments

Output per system:
    results/<system>/hypotheses.jsonl   {"segment_id": ..., "text": ...}, one line per segment, dataset order
    results/<system>/errors.jsonl       segments that failed after all retries (re-run the command to retry them)
    results/<system>/run_info.json      model, parameters, date, environment

Segments already in hypotheses.jsonl are skipped, so an interrupted run continues where it stopped.
API keys are read from the environment or from a .env file (see .env.example).
"""
import argparse
import datetime
import importlib.metadata
import json
import os
import platform
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from santral import providers
from santral.data import load_env, load_segments

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "results")
PACKAGES = ["requests", "huggingface_hub", "torch", "transformers", "openai", "elevenlabs", "google-genai",
            "assemblyai", "speechmatics-python"]


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def with_retries(fn, arg, retries):
    for attempt in range(retries + 1):
        try:
            return fn(arg), None
        except NotImplementedError:
            raise
        except Exception as e:  # noqa: BLE001  network and API errors are retried
            error = f"{type(e).__name__}: {e}"
            time.sleep(2 ** attempt)
    return None, error


def package_versions():
    out = {}
    for name in PACKAGES:
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    return out


def run(system, segments, order, args):
    mod = providers.get(system)
    missing = [k for k in mod.ENV if not os.environ.get(k)]
    if missing:
        sys.exit(f"{system}: set {', '.join(missing)} in .env")
    out_dir = os.path.join(RESULTS, system)
    os.makedirs(out_dir, exist_ok=True)
    hyp_path, err_path = os.path.join(out_dir, "hypotheses.jsonl"), os.path.join(out_dir, "errors.jsonl")

    done = {r["segment_id"]: r["text"] for r in read_jsonl(hyp_path)}
    todo = [s for s in segments if s["segment_id"] not in done]
    print(f"{system}: {len(done)} done, {len(todo)} to transcribe")
    errors, lock, started = {}, threading.Lock(), time.time()

    with open(hyp_path, "a", encoding="utf-8") as out:
        def save(seg, text, error):
            with lock:
                if error is None:
                    done[seg["segment_id"]] = text
                    out.write(json.dumps({"segment_id": seg["segment_id"], "text": text}, ensure_ascii=False) + "\n")
                    out.flush()
                else:
                    errors[seg["segment_id"]] = error
                    print(f"  failed {seg['segment_id']}: {error[:200]}")

        if hasattr(mod, "transcribe_batch"):
            for i in range(0, len(todo), args.batch_size):
                batch = todo[i:i + args.batch_size]
                for seg, text in zip(batch, mod.transcribe_batch([s["audio_path"] for s in batch])):
                    save(seg, text.strip(), None)
                print(f"  {min(i + args.batch_size, len(todo))}/{len(todo)}")
        else:
            with ThreadPoolExecutor(args.workers or mod.WORKERS) as pool:
                futures = {pool.submit(with_retries, mod.transcribe, s["audio_path"], args.retries): s for s in todo}
                for k, fut in enumerate(as_completed(futures), 1):
                    text, error = fut.result()
                    save(futures[fut], (text or "").strip(), error)
                    if k % 100 == 0:
                        print(f"  {k}/{len(todo)}")

    with open(hyp_path, "w", encoding="utf-8") as out:          # rewrite in dataset order for stable diffs
        for sid in sorted(done, key=lambda x: order.get(x, len(order))):
            out.write(json.dumps({"segment_id": sid, "text": done[sid]}, ensure_ascii=False) + "\n")
    with open(err_path, "w", encoding="utf-8") as out:
        for sid, error in errors.items():
            out.write(json.dumps({"segment_id": sid, "error": error}, ensure_ascii=False) + "\n")

    info_path = os.path.join(out_dir, "run_info.json")
    info = json.load(open(info_path, encoding="utf-8")) if os.path.exists(info_path) else {}
    info.update({"system": system, "model": mod.MODEL, "params": mod.PARAMS,
                 "last_run_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "segments_transcribed": len(done), "segments_failed": len(errors),
                 "python": platform.python_version(), "packages": package_versions()})
    info.setdefault("first_run_utc", info["last_run_utc"])
    json.dump(info, open(info_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"{system}: {len(done)} transcribed, {len(errors)} failed, {time.time() - started:.0f} s")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("systems", nargs="+", choices=providers.SYSTEMS)
    p.add_argument("--limit", type=int, help="only the first N segments (for testing)")
    p.add_argument("--workers", type=int, help="parallel requests (default: the provider's WORKERS)")
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--batch-size", type=int, default=16, help="batch size for local models")
    args = p.parse_args()
    load_env()
    all_segments = load_segments()
    order = {s["segment_id"]: i for i, s in enumerate(all_segments)}
    segments = all_segments[:args.limit] if args.limit else all_segments
    for system in args.systems:
        run(system, segments, order, args)


if __name__ == "__main__":
    main()
