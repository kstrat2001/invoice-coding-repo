#!/usr/bin/env python3
"""Checks the eval itself: correct replies in different styles must pass, wrong ones must fail,
and every invoice must print the dates that rule 5 needs.

    python3 eval/selfcheck.py                     this version, with its generator and hashes
    python3 eval/selfcheck.py --eval-dir <dir>    the replies and invoices of another version's eval/

Every reply goes through that version's grade.py and through its workloads with the
comparison darkmux uses (expect.py); both must give the right verdict. Stdlib only.
"""
import argparse
import hashlib
import importlib.util
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from expect import grade

EVAL = Path(__file__).resolve().parent
ROOT = EVAL.parent
BATCHES = [f"batch-{n:02d}" for n in range(1, 5)]
MONTH = (r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:tember)?"
         r"|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b")
DATE = rf"(?:\d{{4}}-\d\d-\d\d|\d\d {MONTH} \d{{4}}|{MONTH} \d{{1,2}}, \d{{4}})"
# Codes for things bought by the month, the day or the event; everything else is goods or finished work.
SPAN_CODES = {"1400", "6100", "6150", "6210", "6220", "6230", "6300", "6600", "6610", "6700", "6800", "6900",
              "6950", "7100", "7200", "7300", "7400", "7500"}


def replies(codes, sponsorship):
    """(name, reply text, must pass) for one batch; `codes` maps each invoice to its right code."""
    text = json.dumps(codes)
    first, last = list(codes)[0], list(codes)[-1]

    def but(**changes):
        return json.dumps({**codes, **changes})

    yield "codes as strings", text, True
    yield "codes as integers", json.dumps({k: int(v) for k, v in codes.items()}), True
    yield "codes as decimals", json.dumps({k: float(v) for k, v in codes.items()}), True
    yield "strings and numbers mixed", but(**{last: int(codes[last])}), True
    yield "another order, indented", json.dumps(dict(reversed(codes.items())), indent=2), True
    yield "fenced", f"```json\n{text}\n```", True
    yield "prose with a brace around it", f"Using {{invoice: code}}: {text}\nDone.", True
    yield "spaces around a code", but(**{first: f" {codes[first]} "}), True
    yield "an extra key", but(note="checked"), True
    for number in sponsorship:
        yield f"sponsorship {number} coded as prepaid", but(**{number: "1400"}), False
    yield "one wrong code", but(**{first: "7600" if codes[first] != "7600" else "6500"}), False
    yield "one code not in the chart", but(**{first: "9999"}), False
    yield "one invoice missing", json.dumps({k: v for k, v in codes.items() if k != first}), False
    yield "one invoice number misspelled", json.dumps({(k + "0" if k == first else k): v for k, v in codes.items()}), False
    yield "a decimal written as a string", but(**{first: codes[first] + ".0"}), False
    yield "a code in a list", but(**{first: [codes[first]]}), False
    yield "a code in an object", but(**{first: {"code": codes[first]}}), False
    yield "a code with its name", but(**{first: codes[first] + " Rent"}), False
    yield "a null code", but(**{first: None}), False
    yield "every code the same", json.dumps(dict.fromkeys(codes, "5100")), False
    yield "the answer nested under a key", json.dumps({"codes": codes}), False
    yield "a list of pairs", json.dumps([list(pair) for pair in codes.items()]), False
    yield "a draft object first", f"{but(**{first: '9999'})}\nCorrected: {text}", False
    yield "cut off", text[:-20], False
    yield "cut off with a whole answer nested in it", f'{{"draft": {text}, "final": {{"{first}"', False
    for end in ("1.", "1e", "-", '"\\ud83d'):
        yield f"cut off at {end} after a whole answer nested in it", f'{{"draft": {text}, "note": {end}', False
    for value in ("1e999", '"\\ud800"', "NaN"):
        yield f"an extra key darkmux cannot read: {value}", f'{text[:-1]}, "note": {value}}}', False
    yield "an extra key with a paired surrogate", f'{text[:-1]}, "note": "\\ud83d\\udeb2"}}', True
    yield "empty", "", False


def check_replies(root):
    bad = total = 0
    key = json.loads((root / "answer-key.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "reply.txt"
        for batch in BATCHES:
            expect = json.loads((root / "workloads" / f"invoice-coding-{batch}.json").read_text())["workload"]["verify"]["expect"]
            codes = {number: entry["code"] for number, entry in key[batch].items()}
            for number in codes:  # every invoice counts, whatever the wrong code is
                for wrong in {"1400", "5100", "6500"} - {codes[number]}:
                    if grade(expect, json.dumps({**codes, number: wrong}))[0] != [number]:
                        bad += 1
                        print(f"FAIL {batch}: {number} coded {wrong} is not a miss of that invoice")
            sponsorship = [n for n, e in key[batch].items() if e["kind"] == "sponsorship"]
            for name, text, right in replies(codes, sponsorship):
                path.write_text(text, encoding="utf-8")
                ran = subprocess.run([sys.executable, "-B", str(root / "grade.py"), batch, str(path)], capture_output=True, text=True)
                wrong = ["darkmux's comparison"] if (not grade(expect, text)[0]) != right else []
                wrong += ["grade.py"] if (ran.returncode == 0) != right else []
                total += 1
                if wrong:
                    bad += 1
                    print(f"FAIL {batch}: {name}: must {'pass' if right else 'fail'}, but {' and '.join(wrong)} disagrees")
    print(f"{total} replies, {bad} graded wrong")
    return bad


def read_date(text):
    for style in ("%Y-%m-%d", "%d %b %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, style).date()
        except ValueError:
            pass
    raise ValueError(text)


def check_dates(root):
    """Rule 5, read back from the text the model gets: whether each code follows from the printed dates."""
    bad = seen = 0
    key = json.loads((root / "answer-key.json").read_text(encoding="utf-8"))
    for batch in BATCHES:
        parts = re.split(r"^=== INVOICE (.+) ===$", (root.parent / "inputs" / f"{batch}.txt").read_text(encoding="utf-8"), flags=re.M)
        invoices = dict(zip(parts[1::2], parts[2::2]))
        if set(invoices) != set(key[batch]):
            bad += 1
            print(f"FAIL {batch}: the input and the answer key hold different invoices")
        for number, text in invoices.items():
            code, why = key[batch][number]["code"], None
            issued = read_date(re.search(DATE, text).group())
            period = re.search(rf"^(?:Period covered: |Service period: |- Coverage: )({DATE})", text, re.M)
            lines = "\n".join(line for line in text.splitlines() if "$" in line)
            if period:
                days = (read_date(period.group(1)) - issued).days
                if code != "6300" and (days > 90) != (code == "1400"):
                    why = f"its period starts {days} days after the invoice date"
            elif code in SPAN_CODES and not re.search(MONTH, lines) and "Printed flyers" not in lines:
                why = "it covers a span of time and does not say which"
            seen += 1
            if why:
                bad += 1
                print(f"FAIL {batch}: {number} is keyed {code}, but {why}")
    print(f"{seen} invoices, {bad} whose own dates do not settle rule 5")
    return bad


def load_generator():
    spec = importlib.util.spec_from_file_location("generate", EVAL / "tools" / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_generator():
    """It writes the committed files, and refuses an invoice whose period is missing or unclear."""
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)
        for name in ("chart", "eval/roles", "eval/tools"):
            shutil.copytree(ROOT / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run([sys.executable, "-B", str(copy / "eval" / "tools" / "generate.py")], check=True)
        for name in ("inputs", "invoices", "evals", "eval/workloads"):
            made = {p.relative_to(copy): p.read_bytes() for p in (copy / name).rglob("*") if p.is_file()}
            kept = {p.relative_to(ROOT): p.read_bytes() for p in (ROOT / name).rglob("*") if p.is_file()}
            if made != kept:
                failures.append(f"{name}/ is not what the generator writes")
        if (copy / "eval" / "answer-key.json").read_bytes() != (EVAL / "answer-key.json").read_bytes():
            failures.append("answer-key.json is not what the generator writes")
    generator = load_generator()
    refused = 0
    for kind, (code, tags, builder) in generator.KINDS.items():
        for seed in range(8):
            invoice = {"kind": kind, "code": code, "tags": list(tags), "notes": [], "date": date(2026, 10, 1 + seed * 4)}
            builder(random.Random(seed), invoice)
            generator.refuse_unclear_period(invoice)
            had = invoice.pop("period", None) or invoice.pop("dated_in_line", None)
            if had:
                try:
                    generator.refuse_unclear_period(invoice)
                    failures.append(f"an invoice of kind {kind} with no stated period is not refused")
                except ValueError:
                    refused += 1
    for text in failures:
        print(f"FAIL {text}")
    print(f"generator: {refused} invoices without their period refused, {len(failures)} problems")
    return len(failures)


def check_hashes():
    listed = dict(reversed(line.split("  ", 1)) for line in (ROOT / "SHA256SUMS").read_text().splitlines())
    wrong = [name for name, want in listed.items()
             if not (ROOT / name).is_file() or hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != want]
    print(f"SHA256SUMS: {len(listed)} files, {len(wrong)} do not match" + "".join(f"\n  {name}" for name in wrong))
    return len(wrong)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-dir", type=Path)
    given = parser.parse_args().eval_dir
    target = (given or EVAL).resolve()
    failed = check_replies(target) + check_dates(target)
    if not given:
        failed += check_generator() + check_hashes()
    sys.exit(1 if failed else 0)
