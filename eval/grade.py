"""Stdlib reference grader: python3 eval/grade.py <batch> <reply file>.

Applies the batch's own workload (verify.expect) with the comparison darkmux
uses, eval/expect.py. Prints fields correct/expected, then the misses broken
down by policy rule (tag), and exits 0 only when every invoice matches.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from expect import first_object, grade

HERE = Path(__file__).resolve().parent


def main() -> int:
    batch, reply = sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8")
    key = json.loads((HERE / "answer-key.json").read_text(encoding="utf-8"))[batch]
    workload = json.loads((HERE / "workloads" / f"invoice-coding-{batch}.json").read_text(encoding="utf-8"))
    missed, unreadable = grade(workload["workload"]["verify"]["expect"], reply)
    if unreadable:
        print(f"fields 0/{len(key)}: {unreadable}")
        return 1
    print(f"fields {len(key) - len(missed)}/{len(key)}: " + (f"missed {', '.join(missed)}" if missed else "all match"))
    if not missed:
        return 0
    answer = first_object(reply)[0]
    for number in missed:
        got = json.dumps(answer[number]) if number in answer else "no entry"
        print(f"  {number}: expected {key[number]['code']} ({key[number]['kind']}), got {got}")
    by_tag = Counter(tag for number in missed for tag in (key[number]["tags"] or ["plain"]))
    print("  misses by rule: " + ", ".join(f"{t} {n}" for t, n in by_tag.most_common()))
    return 1


if __name__ == "__main__":
    sys.exit(main())
