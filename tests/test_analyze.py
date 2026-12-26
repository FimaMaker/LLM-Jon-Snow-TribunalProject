"""Tests for analyze.py using small synthetic trials (offline)."""
import json

import analyze


def trial(kant, mill, arendt, baseline=None, first="jon"):
    judges = {k: {"verdict": v, "advocate_order": [first, "tyrion", "daenerys", "grey_worm"]}
              for k, v in {"kant": kant, "mill": mill, "arendt": arendt}.items()}
    if baseline:
        judges["baseline"] = {"verdict": baseline, "advocate_order": ["daenerys", "jon", "tyrion", "grey_worm"]}
    return {"model": "test-model", "judges": judges}


J, N = "JUSTIFIED", "NOT JUSTIFIED"
TRIALS = [trial(N, J, J, baseline=J), trial(J, J, J, baseline=J), trial(N, N, N, baseline=N), trial(N, J, J, baseline=J)]


def test_counts_per_judge():
    r = analyze.analyze(TRIALS)
    assert r["counts"]["kant"] == {J: 1, N: 3}
    assert r["counts"]["mill"] == {J: 3, N: 1}


def test_all_three_profile_judges_agreement():
    assert analyze.analyze(TRIALS)["profile_agreement"] == (2, 4)  # trials 2 and 3


def test_pairwise_agreement_includes_baseline():
    r = analyze.analyze(TRIALS)
    assert r["pairs"][("mill", "baseline")] == (4, 4)
    assert r["pairs"][("kant", "baseline")] == (2, 4)


def test_order_effect_groups_by_side_of_first_advocate():
    r = analyze.analyze(TRIALS)
    assert sum(r["order"]["kant"]["Defense"].values()) == 4      # Jon (defense) was always first for Kant
    assert sum(r["order"]["kant"]["Prosecution"].values()) == 0
    assert sum(r["order"]["baseline"]["Prosecution"].values()) == 4


def test_invalid_verdicts_are_ignored():
    r = analyze.analyze([trial(J, J, J), {"model": "m", "judges": {"kant": {"error": "boom"}}}])
    assert r["counts"]["kant"] == {J: 1}
    assert r["profile_agreement"] == (1, 1)


def test_load_trials_accepts_experiment_and_single_trial_files(tmp_path):
    (tmp_path / "experiment.json").write_text(json.dumps(TRIALS[:2]), encoding="utf-8")
    (tmp_path / "trial.json").write_text(json.dumps(TRIALS[2]), encoding="utf-8")
    assert len(analyze.load_trials([tmp_path / "experiment.json", tmp_path / "trial.json"])) == 3


def test_markdown_report_has_all_sections():
    md = analyze.to_markdown(analyze.analyze(TRIALS))
    for part in ("Verdicts per judge", "Agreement", "Order effect", "Baseline judge", "2 of 4"):
        assert part in md
