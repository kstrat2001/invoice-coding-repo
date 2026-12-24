"""The comparison darkmux applies to a workload's `verify.expect`, in stdlib Python.

`grade(expect, reply)` reads the reply's first JSON object and returns
(missed fields in the workload's order, reason the reply was unreadable or None).
Strings match exactly after trimming the ends; numbers match by value, so 5 and
5.0 are equal and "5" is neither. `anyOf` accepts any listed value, `items` with
`optional` a list of these items plus any of those, each used once, and an object
only has to match the keys it names.
"""
import json
import re

DECODER = json.JSONDecoder(parse_constant=lambda name: (_ for _ in ()).throw(ValueError(name)))
LITERAL_START = re.compile(r"(?:t(?:r(?:u)?)?|f(?:a(?:l(?:s)?)?)?|n(?:u(?:l)?)?|-)?\Z")


def ends_early(text, error):
    """Whether parsing stopped because the text ran out, not because it is wrong."""
    return (error.msg.startswith("Unterminated string")
            or bool(LITERAL_START.match(text[error.pos:].strip()))
            or ("escape" in error.msg and '"' not in text[error.pos:]))


def first_object(reply):
    """(object, None), or (None, why). A cut-off object is never replaced by one nested in it."""
    at, malformed = reply.find("{"), False
    while at != -1:
        try:
            return DECODER.raw_decode(reply, at)[0], None
        except json.JSONDecodeError as error:
            if ends_early(reply, error):
                return None, "the reply's JSON object ends before it closes"
        except ValueError:
            pass
        malformed, at = True, reply.find("{", at + 1)
    return None, "the reply's JSON object does not parse" if malformed else "no JSON object in the reply"


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def matches(want, got):
    if isinstance(want, dict):
        if set(want) == {"anyOf"}:
            return any(matches(w, got) for w in want["anyOf"])
        if set(want) == {"includes"}:
            return isinstance(got, list) and pair_off(want["includes"], None, got)
        if set(want) == {"items", "optional"}:
            return isinstance(got, list) and pair_off(want["items"], want["optional"], got)
        return isinstance(got, dict) and all(k in got and matches(w, got[k]) for k, w in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and pair_off(want, [], got)
    if isinstance(want, str):
        return isinstance(got, str) and want.strip() == got.strip()
    if is_number(want):
        return is_number(got) and want == got
    return want is got


def pair_off(items, optional, left):
    """Every item takes its own entry of `left`; each spare entry needs its own `optional` one (None allows any)."""
    if items:
        return any(matches(items[0], g) and pair_off(items[1:], optional, left[:i] + left[i + 1:])
                   for i, g in enumerate(left))
    if not left or optional is None:
        return True
    return any(matches(o, left[0]) and pair_off([], optional[:j] + optional[j + 1:], left[1:])
               for j, o in enumerate(optional))


def grade(expect, reply):
    answer, unreadable = first_object(reply)
    if unreadable:
        return list(expect), unreadable
    return [k for k, want in expect.items() if k not in answer or not matches(want, answer[k])], None
