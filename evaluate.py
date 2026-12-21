"""Score every system in results/ against the references.

    python evaluate.py                       # all systems that have results/<system>/hypotheses.jsonl
    python evaluate.py deepgram soniox

Writes results/tables/wer_<grouping>.csv (overall, condition, domain, scenario, tags) and prints the overall table.
WER is corpus-level after normalization (santral/normalization.py). 95% confidence intervals come from a call-level
bootstrap (calls are resampled with replacement). A segment without a hypothesis is scored as an empty
transcript (all reference words deleted); the 'missing' column counts these.
"""
import argparse
import csv
import json
import os

import numpy as np

from santral.data import load_segments
from santral.normalization import align, normalize_pair

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(ROOT, "results")
TABLES = os.path.join(RESULTS, "tables")
TAGS = ["has_number", "has_spelling", "has_email"]
BOOTSTRAP, SEED = 1000, 0


def available_systems():
    if not os.path.isdir(RESULTS):
        return []
    return sorted(d for d in os.listdir(RESULTS)
                  if os.path.exists(os.path.join(RESULTS, d, "hypotheses.jsonl")))


def load_hypotheses(system):
    with open(os.path.join(RESULTS, system, "hypotheses.jsonl"), encoding="utf-8") as f:
        return {r["segment_id"]: r["text"] for r in map(json.loads, f) if r}


def score_segments(segments, hyps):
    """Per-segment counts: substitutions, deletions, insertions, reference words, char errors, reference chars."""
    rows = []
    for seg in segments:
        r, h = normalize_pair(seg["text"], hyps.get(seg["segment_id"], ""))
        rw, hw = r.split(), h.split()
        if rw:
            s, d, i = align(rw, hw)
            ce = sum(align(list(r), list(h)))
        else:
            s, d, i, ce = 0, 0, len(hw), len(h)
        rows.append((s, d, i, len(rw), ce, len(r)))
    return np.array(rows, dtype=np.int64).reshape(-1, 6)


def summarize(counts, calls):
    """Corpus WER/CER with a call-level bootstrap 95% CI for WER."""
    s, d, i, n, ce, nc = counts.sum(axis=0)
    wer = (s + d + i) / max(1, n)
    ids, inv = np.unique(calls, return_inverse=True)
    per_call_err = np.bincount(inv, weights=counts[:, 0] + counts[:, 1] + counts[:, 2], minlength=len(ids))
    per_call_ref = np.bincount(inv, weights=counts[:, 3], minlength=len(ids))
    rng = np.random.default_rng(SEED)
    pick = rng.integers(0, len(ids), size=(BOOTSTRAP, len(ids)))
    boot = per_call_err[pick].sum(axis=1) / np.maximum(1, per_call_ref[pick].sum(axis=1))
    low, high = np.percentile(boot, [2.5, 97.5])
    return {"segments": len(counts), "calls": len(ids), "ref_words": int(n),
            "wer": round(100 * wer, 2), "wer_ci_low": round(100 * low, 2), "wer_ci_high": round(100 * high, 2),
            "cer": round(100 * ce / max(1, nc), 2), "sub": int(s), "del": int(d), "ins": int(i)}


def groupings(segments):
    yield "overall", {"all": [True] * len(segments)}
    for key in ["condition", "domain", "scenario"]:
        values = sorted({seg[key] for seg in segments})
        yield key, {v: [seg[key] == v for seg in segments] for v in values}
    tags = {}
    for cond in sorted({seg["condition"] for seg in segments}):
        for tag in TAGS:
            tags[f"{cond}+{tag}"] = [seg["condition"] == cond and seg[tag] for seg in segments]
        tags[f"{cond}+untagged"] = [seg["condition"] == cond and not any(seg[t] for t in TAGS) for seg in segments]
    yield "tags", tags


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("systems", nargs="*")
    args = p.parse_args()
    systems = args.systems or available_systems()
    if not systems:
        raise SystemExit("no results found; run transcribe.py first")
    segments = load_segments()
    calls = np.array([seg["call_id"] for seg in segments])
    scored = {}
    for system in systems:
        hyps = load_hypotheses(system)
        scored[system] = (score_segments(segments, hyps), sum(seg["segment_id"] not in hyps for seg in segments))

    os.makedirs(TABLES, exist_ok=True)
    for name, groups in groupings(segments):
        rows = []
        for system, (counts, missing) in scored.items():
            for group, mask in groups.items():
                mask = np.array(mask)
                if mask.any():
                    rows.append({"system": system, "group": group, **summarize(counts[mask], calls[mask]),
                                 **({"missing": missing} if name == "overall" else {})})
        with open(os.path.join(TABLES, f"wer_{name}.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        if name == "overall":
            print(f"{'system':14} {'WER':>6} {'95% CI':>15} {'CER':>6} {'S/D/I':>16} {'missing':>8}")
            for r in sorted(rows, key=lambda r: r["wer"]):
                print(f"{r['system']:14} {r['wer']:6.2f} {r['wer_ci_low']:7.2f}–{r['wer_ci_high']:<7.2f} {r['cer']:6.2f} "
                      f"{r['sub']:>5}/{r['del']}/{r['ins']:<5} {r['missing']:>8}")
    print(f"tables written to {os.path.relpath(TABLES, ROOT)}/")


if __name__ == "__main__":
    main()
