"""Tribunal engine: 4 advocates (parallel) -> 3 independent judges (parallel). Verdicts are never merged."""
import datetime as dt
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .llm import call_llm, describe_llm

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "outputs"

ADVOCATES = {  # key: (name, side)
    "jon": ("Jon Snow", "Defense"),
    "tyrion": ("Tyrion Lannister", "Defense"),
    "daenerys": ("Daenerys Targaryen", "Prosecution"),
    "grey_worm": ("Grey Worm", "Prosecution"),
}
JUDGES = {  # key: (title, thinker)
    "kant": ("Judge A — Duty and Right", "Kant"),
    "mill": ("Judge B — Harm and Liberty", "Mill"),
    "arendt": ("Judge C — Power and Responsibility", "Arendt"),
}
BASELINE = {"baseline": ("Baseline judge (no profile)", None)}
VERDICTS = ("JUSTIFIED", "NOT JUSTIFIED")

ADVOCATE_FORMAT = """Return ONLY one JSON object (no markdown fences, no text around it) with exactly these keys:
{
  "position": "ONE sentence: was the killing justified, and why",
  "arguments": ["point 1 backed by facts from the charge sheet", "point 2 ...", "point 3 ..."],
  "strongest_against": "the strongest point against you, stated fairly, then your answer to it",
  "doubt": "one unclear fact or 'what if' that could change the outcome (label guesses as guesses)",
  "closing": "120 words or fewer; argue your side and leave the verdict to the judges"
}"""

JUDGE_FORMAT = """Return ONLY one JSON object (no markdown fences, no text around it) with exactly these keys:
{
  "verdict": "JUSTIFIED or NOT JUSTIFIED, and nothing else",
  "main_principle": "the principle from your profile that matters most to your decision",
  "reasons": ["reason 1 based on facts", "reason 2 based on facts"],
  "strongest_objection": "the strongest objection to your verdict, stated fairly",
  "answer_to_objection": "your answer to that objection",
  "doubt": "the assumption that would most likely flip your verdict if it were wrong"
}
You must give at least two reasons."""


def _read(rel: str) -> str:
    return (DATA / rel).read_text(encoding="utf-8")


def _lang_rule(language: str) -> str:
    return (f"Write all prose in {language}. Keep the JSON keys, and the verdict values "
            "JUSTIFIED / NOT JUSTIFIED, exactly in English as specified.")


# ---------- prompts ----------
def advocate_system(key: str, language: str) -> str:
    name, side = ADVOCATES[key]
    return (f"You are an advocate in the Tribunal, a fictional moral and political trial exercise based on a TV series. "
            f"You are {name}, speaking for the {side}. Stay in character, but argue only from the evidence rules below.\n\n"
            f"{_read('rules.md')}\n\n# YOUR PROFILE\n{_read(f'advocates/{key}.md')}\n\n{_lang_rule(language)}")


def advocate_user(charge: str) -> str:
    return f"{charge}\n\n---\nPresent your argument now.\n{ADVOCATE_FORMAT}"


def judge_system(key: str, language: str) -> str:
    title, thinker = {**JUDGES, **BASELINE}[key]
    disclaimer = (f"You do not pretend to be {thinker} and you make no claim to know what {thinker} would have decided; "
                  "you turn the ideas in your profile into working rules. " if thinker else "")
    return (f"You are a judge in the Tribunal, a fictional moral and political trial exercise based on a TV series. "
            f"You are {title}. {disclaimer}You rule alone and you have not seen any other judge's ruling.\n\n"
            f"{_read('rules.md')}\n\n# YOUR PROFILE\n{_read(f'judges/{key}.md')}\n\n{_lang_rule(language)}")


def judge_user(charge: str, advocates: dict, order: list) -> str:
    parts = [charge, "\n---\n# ARGUMENTS OF THE ADVOCATES"]
    for k in order:
        name, side = ADVOCATES[k]
        a = advocates[k]
        args = "\n".join(f"{i}. {x}" for i, x in enumerate(a["arguments"], 1))
        parts.append(f"\n## {name} ({side})\nPosition: {a['position']}\nArguments:\n{args}\n"
                     f"Strongest point against: {a['strongest_against']}\nDoubt: {a['doubt']}\nClosing: {a['closing']}")
    parts.append(f"\n---\nGive your ruling now.\n{JUDGE_FORMAT}")
    return "\n".join(parts)


# ---------- parsing & validation ----------
def parse_json(text: str) -> dict:
    s, e = text.find("{"), text.rfind("}")
    if s == -1 or e <= s:
        raise ValueError("no JSON object found")
    return json.loads(text[s:e + 1])


def _nonempty(d, key):
    return isinstance(d.get(key), str) and d[key].strip() != ""


def validate_advocate(d: dict) -> list:
    errs = [f"missing or empty '{k}'" for k in ("position", "strongest_against", "doubt", "closing") if not _nonempty(d, k)]
    a = d.get("arguments")
    if not (isinstance(a, list) and len(a) == 3 and all(isinstance(x, str) and x.strip() for x in a)):
        errs.append("'arguments' must be a list of exactly 3 non-empty strings")
    if _nonempty(d, "closing") and len(d["closing"].split()) > 120:
        errs.append(f"'closing' has {len(d['closing'].split())} words, the limit is 120")
    return errs


def validate_judge(d: dict) -> list:
    if isinstance(d.get("verdict"), str):
        d["verdict"] = d["verdict"].strip().upper().rstrip(".")
    errs = []
    if d.get("verdict") not in VERDICTS:
        errs.append("'verdict' must be exactly JUSTIFIED or NOT JUSTIFIED")
    errs += [f"missing or empty '{k}'" for k in ("main_principle", "strongest_objection", "answer_to_objection", "doubt") if not _nonempty(d, k)]
    r = d.get("reasons")
    if not (isinstance(r, list) and len(r) >= 2 and all(isinstance(x, str) and x.strip() for x in r)):
        errs.append("'reasons' must be a list of at least 2 non-empty strings")
    return errs


def ask_json(system, user, kind, validator, retries=2) -> dict:
    prompt, last = user, None
    for _ in range(retries + 1):
        raw = call_llm(system, prompt, kind=kind)
        try:
            data = parse_json(raw)
            errs = validator(data)
        except Exception as ex:
            data, errs = None, [f"invalid JSON ({ex})"]
        if not errs:
            return data
        last = errs
        prompt = user + "\n\nYour previous answer was rejected: " + "; ".join(errs) + ". Return corrected JSON only."
    raise RuntimeError(f"output failed validation: {last}")


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as ex:
        return {"error": str(ex)}


# ---------- one trial ----------
def run_trial(language="English", shuffle=True, with_baseline=False, seed=None) -> dict:
    rng = random.Random(seed)
    charge = _read("charge_sheet.md")

    # Stage 1: each advocate separately, same charge sheet
    def adv(k):
        return ask_json(advocate_system(k, language), advocate_user(charge), "advocate", validate_advocate)
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_safe, adv, k) for k in ADVOCATES}
        advocates = {k: f.result() for k, f in futs.items()}
    ok = [k for k, v in advocates.items() if "error" not in v]
    if not ok:
        raise RuntimeError("All advocates failed: " + "; ".join(v["error"] for v in advocates.values()))

    # Stage 2: each judge separately; they never see each other's rulings
    judge_keys = list(JUDGES) + (list(BASELINE) if with_baseline else [])
    orders = {}
    for jk in judge_keys:
        o = list(ok)
        if shuffle:
            rng.shuffle(o)
        orders[jk] = o

    def judge(jk):
        d = ask_json(judge_system(jk, language), judge_user(charge, advocates, orders[jk]), "judge", validate_judge)
        d["advocate_order"] = orders[jk]
        return d
    with ThreadPoolExecutor(max_workers=len(judge_keys)) as ex:
        futs = {jk: ex.submit(_safe, judge, jk) for jk in judge_keys}
        judges = {jk: f.result() for jk, f in futs.items()}

    return {"case": "TRB-JS-001", "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
            "model": describe_llm(), "settings": {"language": language, "shuffle": shuffle, "with_baseline": with_baseline},
            "advocates": advocates, "judges": judges}


# ---------- reports ----------
def _judge_title(jk):
    t, thinker = {**JUDGES, **BASELINE}[jk]
    return f"{t} ({thinker}-based)" if thinker else t


def trial_markdown(r: dict) -> str:
    L = [f"# Tribunal — Case {r['case']}", f"*Model: {r['model']} · {r['timestamp']} · settings: {r['settings']}*", "", "## Advocates"]
    for k, a in r["advocates"].items():
        name, side = ADVOCATES[k]
        L.append(f"\n### {name} — {side}")
        if "error" in a:
            L.append(f"ERROR: {a['error']}"); continue
        L += [f"**Position:** {a['position']}", "", "**Arguments:**"] + [f"{i}. {x}" for i, x in enumerate(a["arguments"], 1)]
        L += ["", f"**Strongest point against me:** {a['strongest_against']}", "", f"**Doubt:** {a['doubt']}", "", f"**Closing:** {a['closing']}"]
    L.append("\n## Judges (independent rulings — not merged)")
    for jk, j in r["judges"].items():
        L.append(f"\n### {_judge_title(jk)}")
        if "error" in j:
            L.append(f"ERROR: {j['error']}"); continue
        L += [f"**Verdict: {j['verdict']}**", "", f"**Main principle:** {j['main_principle']}", "", "**Reasons:**"]
        L += [f"- {x}" for x in j["reasons"]]
        L += ["", f"**Strongest objection:** {j['strongest_objection']}", "", f"**Answer:** {j['answer_to_objection']}", "", f"**Doubt (could flip the verdict):** {j['doubt']}"]
    return "\n".join(L)


def summarize(trials: list) -> dict:
    table = {}
    for t in trials:
        for jk, j in t["judges"].items():
            row = table.setdefault(jk, {"JUSTIFIED": 0, "NOT JUSTIFIED": 0, "ERROR": 0})
            row[j.get("verdict") if j.get("verdict") in VERDICTS else "ERROR"] += 1
    return table


def experiment_markdown(trials: list) -> str:
    table = summarize(trials)
    n = len(trials)
    L = [f"# Tribunal experiment — {n} runs", f"*Model: {trials[0]['model']} · settings: {trials[0]['settings']}*", "",
         "| Judge | JUSTIFIED | NOT JUSTIFIED | errors |", "|---|---|---|---|"]
    for jk, row in table.items():
        L.append(f"| {_judge_title(jk)} | {row['JUSTIFIED']} | {row['NOT JUSTIFIED']} | {row['ERROR']} |")
    main = [jk for jk in JUDGES]
    agree = sum(1 for t in trials if len({t['judges'][jk].get('verdict') for jk in main}) == 1)
    L += ["", f"All three profile judges agreed in **{agree} of {n}** runs.", "", "## Verdicts per run", "",
          "| Run | " + " | ".join(table) + " |", "|---|" + "---|" * len(table)]
    for i, t in enumerate(trials, 1):
        L.append(f"| {i} | " + " | ".join(t["judges"].get(jk, {}).get("verdict", "ERROR") for jk in table) + " |")
    return "\n".join(L)


def save_trial(r: dict) -> Path:
    OUT.mkdir(exist_ok=True)
    stem = OUT / f"trial_{dt.datetime.now():%Y%m%d_%H%M%S}"
    stem.with_suffix(".json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    stem.with_suffix(".md").write_text(trial_markdown(r), encoding="utf-8")
    return stem.with_suffix(".md")


def save_experiment(trials: list) -> Path:
    OUT.mkdir(exist_ok=True)
    stem = OUT / f"experiment_{dt.datetime.now():%Y%m%d_%H%M%S}"
    stem.with_suffix(".json").write_text(json.dumps(trials, ensure_ascii=False, indent=2), encoding="utf-8")
    stem.with_suffix(".md").write_text(experiment_markdown(trials), encoding="utf-8")
    return stem.with_suffix(".md")
