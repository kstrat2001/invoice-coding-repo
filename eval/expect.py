"""The comparison darkmux applies to a workload's `verify.expect`, in stdlib Python.

`grade(expect, reply)` reads the reply's first JSON object and returns
(missed fields in the workload's order, reason the reply was unreadable or None).
Strings match exactly after trimming the ends; numbers match by value, so 5 and
5.0 are equal and "5" is neither. `anyOf` accepts any listed value, `items` with
`optional` a list of these items plus any of those, each used once, and an object
only has to match the keys it names.
"""
import math
import re

NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
CUT_NUMBER = re.compile(r"-?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?[eE][+-]?|(?:0|[1-9][0-9]*)\.)?\Z")
PLAIN = re.compile(r'[^"\\\x00-\x1f]*')
ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
WORDS = {"t": ("true", True), "f": ("false", False), "n": ("null", None)}
MAX_DEPTH = 127
# The characters Rust's `trim` removes; Python's strip() also removes U+001C to U+001F.
SPACE = "\t\n\v\f\r \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000" + "".join(map(chr, range(0x2000, 0x200b)))


class CutOff(Exception):
    """The text ended inside the value."""


class Malformed(Exception):
    """The text is not JSON, or holds a value darkmux's parser refuses."""


class Parser:
    """Strict JSON with the limits of darkmux's parser (serde_json), telling cut-off text from wrong text.

    Python's own json module is looser: it takes 1e999, NaN, lone surrogates and any depth.
    """

    def __init__(self, text, at):
        self.text, self.at = text, at

    def peek(self):
        if self.at >= len(self.text):
            raise CutOff
        return self.text[self.at]

    def take(self):
        char = self.peek()
        self.at += 1
        return char

    def after_space(self):
        while self.peek() in " \t\n\r":
            self.at += 1
        return self.peek()

    def value(self, depth=0):
        char = self.after_space()
        if char == "{" or char == "[":
            if depth == MAX_DEPTH:
                raise Malformed
            self.at += 1
            return self.object(depth + 1) if char == "{" else self.array(depth + 1)
        if char == '"':
            self.at += 1
            return self.string()
        if char in WORDS:
            word, meaning = WORDS[char]
            for expected in word:
                if self.take() != expected:
                    raise Malformed
            return meaning
        return self.number()

    def object(self, depth):
        out = {}
        if self.after_space() == "}":
            self.at += 1
            return out
        while True:
            if self.after_space() != '"':
                raise Malformed
            self.at += 1
            key = self.string()
            if self.after_space() != ":":
                raise Malformed
            self.at += 1
            out[key] = self.value(depth)
            if self.closed("}"):
                return out

    def array(self, depth):
        out = []
        if self.after_space() == "]":
            self.at += 1
            return out
        while True:
            out.append(self.value(depth))
            if self.closed("]"):
                return out

    def closed(self, end):
        char = self.after_space()
        if char != end and char != ",":
            raise Malformed
        self.at += 1
        return char == end

    def number(self):
        found = NUMBER.match(self.text, self.at)
        if CUT_NUMBER.match(self.text, self.at):
            raise CutOff
        if not found or self.text[found.end():found.end() + 1] in tuple("0123456789.eE"):
            raise Malformed
        self.at, digits = found.end(), found.group()
        if math.isinf(float(digits)):
            raise Malformed
        return int(digits) if digits.lstrip("-").isdigit() else float(digits)

    def string(self):
        out = []
        while True:
            run = PLAIN.match(self.text, self.at)
            self.at = run.end()
            out.append(run.group())
            char = self.take()
            if char == '"':
                return "".join(out)
            if char != "\\":
                raise Malformed
            char = self.take()
            if char == "u":
                out.append(self.escaped_unit())
            elif char in ESCAPES:
                out.append(ESCAPES[char])
            else:
                raise Malformed

    def escaped_unit(self):
        first = self.hex4()
        if 0xDC00 <= first <= 0xDFFF:
            raise Malformed
        if not 0xD800 <= first <= 0xDBFF:
            return chr(first)
        if self.take() != "\\" or self.take() != "u":
            raise Malformed
        second = self.hex4()
        if not 0xDC00 <= second <= 0xDFFF:
            raise Malformed
        return chr(0x10000 + ((first - 0xD800) << 10) + second - 0xDC00)

    def hex4(self):
        digits = self.text[self.at:self.at + 4]
        if len(digits.encode("utf-8", "surrogatepass")) < 4:
            raise CutOff
        if not re.fullmatch(r"[0-9a-fA-F]{4}", digits):
            raise Malformed
        self.at += 4
        return int(digits, 16)


def first_object(reply):
    """(object, None), or (None, why). A cut-off object is never replaced by one nested in it."""
    at, malformed = reply.find("{"), False
    while at != -1:
        try:
            return Parser(reply, at).value(), None
        except CutOff:
            return None, "the reply's JSON object ends before it closes"
        except Malformed:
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
        return isinstance(got, str) and want.strip(SPACE) == got.strip(SPACE)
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
