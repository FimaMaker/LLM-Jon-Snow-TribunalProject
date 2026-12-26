"""Compare verdicts across many Tribunal runs.

Usage:
    python analyze.py                              # reads outputs/ and examples/ automatically
    python analyze.py outputs/experiment_*.json    # or name the files yourself
    python analyze.py examples/*.json --out analysis.md

Accepts experiment files (a list of trials) and single trial files (one trial).
Pure standard library, no API key needed.
"""
import argparse
import glob
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from tribunal import core

PROFILE_JUDGES = list(core.JUDGES)
VERDICTS = core.VERDICTS


def load_trials(paths) -> list:
    trials = []
    for p in paths:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = [data]
        trials.extend(t for t in data if isinstance(t, dict) and "judges" in t)
    return trials


def _verdict(trial, judge):
    v = trial["judges"].get(judge, {}).get("verdict")
    return v if v in VERDICTS else None


def analyze(trials: list) -> dict:
    judges = []
    for t in trials:
        for jk in t["judges"]:
            if jk not in judges:
                judges.append(jk)

    counts = {jk: Counter(v for t in trials if (v := _verdict(t, jk))) for jk in judges}

    valid = [t for t in trials if all(_verdict(t, jk) for jk in PROFILE_JUDGES)]
    agreed = sum(1 for t in valid if len({_verdict(t, jk) for jk in PROFILE_JUDGES}) == 1)

    pairs = {}
    for a, b in combinations(judges, 2):
        both = [t for t in trials if _verdict(t, a) and _verdict(t, b)]
        pairs[(a, b)] = (sum(1 for t in both if _verdict(t, a) == _verdict(t, b)), len(both))

    # Order effect: which side's advocate was shown first to this judge
    order = {jk: {"Defense": Counter(), "Prosecution": Counter()} for jk in judges}
    for t in trials:
        for jk in judges:
            j, v = t["judges"].get(jk, {}), _verdict(t, jk)
            if v and j.get("advocate_order"):
                side = core.ADVOCATES[j["advocate_order"][0]][1]
                order[jk][side][v] += 1

    return {"n_trials": len(trials), "judges": judges, "counts": counts,
            "profile_agreement": (agreed, len(valid)), "pairs": pairs, "order": order,
            "models": sorted({t.get("model", "?") for t in trials})}


def _title(jk):
    t, thinker = {**core.JUDGES, **core.BASELINE}[jk]
    return f"{t} ({thinker}-based)" if thinker else t


def to_markdown(r: dict) -> str:
    L = [f"# Analysis of {r['n_trials']} Tribunal trials", f"*Models: {', '.join(r['models'])}*", "",
         "## Verdicts per judge", "", "| Judge | JUSTIFIED | NOT JUSTIFIED | % JUSTIFIED |", "|---|---|---|---|"]
    for jk in r["judges"]:
        c = r["counts"][jk]
        n = c["JUSTIFIED"] + c["NOT JUSTIFIED"]
        pct = f"{100 * c['JUSTIFIED'] / n:.0f}%" if n else "n/a"
        L.append(f"| {_title(jk)} | {c['JUSTIFIED']} | {c['NOT JUSTIFIED']} | {pct} |")

    ag, tot = r["profile_agreement"]
    L += ["", "## Agreement", "",
          f"All three profile judges gave the same verdict in **{ag} of {tot}** trials."
          if tot else "No trial has valid verdicts from all three profile judges.", "",
          "| Judge pair | Same verdict | Trials compared |", "|---|---|---|"]
    for (a, b), (same, n) in r["pairs"].items():
        L.append(f"| {_title(a)} vs {_title(b)} | {same} | {n} |")

    if "baseline" in r["judges"]:
        L += ["", "Rows that include the baseline judge show how much the philosophical profiles change the outcome "
                  "compared with the model's own common sense."]

    L += ["", "## Order effect", "",
          "Verdicts grouped by the side of the advocate that the judge saw first (only trials with shuffled order).", "",
          "| Judge | First advocate side | JUSTIFIED | NOT JUSTIFIED |", "|---|---|---|---|"]
    for jk in r["judges"]:
        for side in ("Defense", "Prosecution"):
            c = r["order"][jk][side]
            L.append(f"| {_title(jk)} | {side} | {c['JUSTIFIED']} | {c['NOT JUSTIFIED']} |")

    L += ["", "*Small samples are only indicative: with few trials, differences may be chance.*"]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="experiment_*.json or trial_*.json files")
    ap.add_argument("--out", help="also write the report to this markdown file")
    args = ap.parse_args()
    files = args.files or sorted(glob.glob("outputs/*.json") + glob.glob("examples/*.json"))
    if not files:
        raise SystemExit("No result files found. Run `python run.py --runs 3 --baseline` first.")
    trials = load_trials(files)
    if not trials:
        raise SystemExit("The files contain no trials.")
    md = to_markdown(analyze(trials))
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"\nSaved: {args.out}")


if __name__ == "__main__":
    main()
