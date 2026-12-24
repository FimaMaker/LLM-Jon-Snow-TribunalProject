"""Offline tests: no API key and no network are needed."""
import json

import pytest

from tribunal import core, llm

GOOD_ADVOCATE = {
    "position": "p", "arguments": ["a1", "a2", "a3"],
    "strongest_against": "s", "doubt": "d", "closing": "short closing",
}
GOOD_JUDGE = {
    "verdict": "JUSTIFIED", "main_principle": "m", "reasons": ["r1", "r2"],
    "strongest_objection": "o", "answer_to_objection": "a", "doubt": "d",
}


@pytest.fixture
def mock_provider(monkeypatch):
    monkeypatch.setenv("PROVIDER", "mock")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


# ---------- parsing ----------
def test_parse_json_ignores_text_and_fences_around_object():
    raw = 'Sure! ```json\n{"a": 1}\n``` hope this helps'
    assert core.parse_json(raw) == {"a": 1}


def test_parse_json_without_object_raises():
    with pytest.raises(ValueError):
        core.parse_json("no json here")


# ---------- validators ----------
def test_valid_advocate_passes():
    assert core.validate_advocate(dict(GOOD_ADVOCATE)) == []


def test_advocate_needs_exactly_three_arguments():
    bad = dict(GOOD_ADVOCATE, arguments=["a1", "a2"])
    assert any("exactly 3" in e for e in core.validate_advocate(bad))


def test_advocate_closing_limit_is_120_words():
    assert core.validate_advocate(dict(GOOD_ADVOCATE, closing="word " * 120)) == []
    errors = core.validate_advocate(dict(GOOD_ADVOCATE, closing="word " * 121))
    assert any("121 words" in e for e in errors)


def test_valid_judge_passes():
    assert core.validate_judge(dict(GOOD_JUDGE)) == []


def test_judge_verdict_is_normalised():
    d = dict(GOOD_JUDGE, verdict=" not justified. ")
    assert core.validate_judge(d) == []
    assert d["verdict"] == "NOT JUSTIFIED"


def test_judge_rejects_unknown_verdict():
    assert core.validate_judge(dict(GOOD_JUDGE, verdict="MAYBE"))


def test_judge_needs_two_reasons():
    assert core.validate_judge(dict(GOOD_JUDGE, reasons=["only one"]))


# ---------- retry on invalid output ----------
def test_ask_json_retries_after_invalid_output(monkeypatch):
    answers = iter(["not json at all", json.dumps(GOOD_JUDGE)])
    calls = []

    def fake(system, user, kind="advocate", max_tokens=0):
        calls.append(user)
        return next(answers)

    monkeypatch.setattr(core, "call_llm", fake)
    result = core.ask_json("sys", "user", "judge", core.validate_judge)
    assert result["verdict"] == "JUSTIFIED"
    assert len(calls) == 2
    assert "rejected" in calls[1]  # the model was told what was wrong


def test_ask_json_gives_up_after_retries(monkeypatch):
    monkeypatch.setattr(core, "call_llm", lambda *a, **k: "still not json")
    with pytest.raises(RuntimeError):
        core.ask_json("sys", "user", "judge", core.validate_judge, retries=1)


# ---------- data files ----------
def test_all_profile_files_exist():
    for key in core.ADVOCATES:
        assert (core.DATA / "advocates" / f"{key}.md").exists()
    for key in list(core.JUDGES) + list(core.BASELINE):
        assert (core.DATA / "judges" / f"{key}.md").exists()
    assert "TRB-JS-001" in (core.DATA / "charge_sheet.md").read_text(encoding="utf-8")


def test_judge_prompt_forbids_pretending_to_be_the_philosopher():
    assert "do not pretend to be Kant" in core.judge_system("kant", "English")


# ---------- full trial in mock mode ----------
def test_trial_has_four_advocates_and_three_valid_verdicts(mock_provider):
    r = core.run_trial()
    assert set(r["advocates"]) == set(core.ADVOCATES)
    assert set(r["judges"]) == set(core.JUDGES)
    for j in r["judges"].values():
        assert j["verdict"] in core.VERDICTS


def test_baseline_judge_is_added_on_request(mock_provider):
    r = core.run_trial(with_baseline=True)
    assert "baseline" in r["judges"]


def test_markdown_report_lists_every_judge(mock_provider):
    md = core.trial_markdown(core.run_trial())
    for title, _ in core.JUDGES.values():
        assert title in md
    assert "not merged" in md


def test_judges_never_see_other_judges_rulings(monkeypatch):
    """Judge prompts are built only from the case and advocate arguments."""
    judge_prompts = []

    def fake(system, user, kind="advocate", max_tokens=0):
        if kind == "advocate":
            return json.dumps(GOOD_ADVOCATE)
        judge_prompts.append(user)
        return json.dumps(dict(GOOD_JUDGE, main_principle="SECRET-RULING-MARKER"))

    monkeypatch.setattr(core, "call_llm", fake)
    core.run_trial()
    assert len(judge_prompts) == 3
    assert all("SECRET-RULING-MARKER" not in p for p in judge_prompts)


# ---------- advocate order ----------
def test_order_is_fixed_without_shuffle(mock_provider):
    r = core.run_trial(shuffle=False)
    orders = {tuple(j["advocate_order"]) for j in r["judges"].values()}
    assert orders == {tuple(core.ADVOCATES)}


def test_shuffle_is_a_permutation_and_reproducible_with_seed(mock_provider):
    a = core.run_trial(shuffle=True, seed=7)
    b = core.run_trial(shuffle=True, seed=7)
    for jk, j in a["judges"].items():
        assert sorted(j["advocate_order"]) == sorted(core.ADVOCATES)
        assert j["advocate_order"] == b["judges"][jk]["advocate_order"]


# ---------- experiment summary ----------
def test_summary_counts_verdicts_per_judge():
    trial = lambda v: {"judges": {"kant": {"verdict": v}}, "model": "m", "settings": {}}
    table = core.summarize([trial("JUSTIFIED"), trial("NOT JUSTIFIED"), trial("JUSTIFIED")])
    assert table["kant"] == {"JUSTIFIED": 2, "NOT JUSTIFIED": 1, "ERROR": 0}


def test_experiment_markdown_reports_agreement(mock_provider):
    md = core.experiment_markdown([core.run_trial(), core.run_trial()])
    assert "| Judge |" in md and "agreed" in md


# ---------- llm adapter ----------
def test_gemini_candidates_prefer_stable_newest_full_models():
    ids = ["gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash",
           "gemini-3.8-flash-tts", "gemini-3.8-live", "gemini-3-flash-preview",
           "gemini-3.1-pro-preview", "embedding-001"]
    ranked = llm._gemini_candidates(ids)
    assert ranked[0] == "gemini-3.8-flash"
    assert "gemini-3.8-flash-tts" not in ranked and "embedding-001" not in ranked
    assert ranked.index("gemini-3-flash-preview") > ranked.index("gemini-3.5-flash-lite")


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("PROVIDER", "nope")
    with pytest.raises(ValueError):
        llm.call_llm("s", "u")


def test_missing_api_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        llm._openai_compatible("gemini", "s", "u", 10)
