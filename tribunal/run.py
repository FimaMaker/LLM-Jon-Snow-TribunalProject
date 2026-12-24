"""Command line runner.  Examples:
    python run.py                      # one trial
    python run.py --runs 5 --baseline  # experiment: 5 trials + baseline judge
    python run.py --mock               # test without an API key
    python run.py --language Russian
"""
import argparse
import os

ap = argparse.ArgumentParser()
ap.add_argument("--runs", type=int, default=1)
ap.add_argument("--language", default="English")
ap.add_argument("--no-shuffle", action="store_true", help="keep advocate order fixed for every judge")
ap.add_argument("--baseline", action="store_true", help="add a judge without a philosophical profile")
ap.add_argument("--mock", action="store_true", help="demo mode, no API calls")
args = ap.parse_args()
if args.mock:
    os.environ["PROVIDER"] = "mock"

from tribunal import core  # noqa: E402  (after env is set)

kw = dict(language=args.language, shuffle=not args.no_shuffle, with_baseline=args.baseline)
if args.runs == 1:
    r = core.run_trial(**kw)
    print(core.trial_markdown(r))
    print("\nSaved:", core.save_trial(r))
else:
    trials = []
    for i in range(args.runs):
        print(f"Run {i + 1}/{args.runs} ...", flush=True)
        trials.append(core.run_trial(**kw))
    print("\n" + core.experiment_markdown(trials))
    print("\nSaved:", core.save_experiment(trials))
