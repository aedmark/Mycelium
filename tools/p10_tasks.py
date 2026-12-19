"""P10-02 task set: small Spore workspaces with hidden tests (docs/INFERENCE_CONTROL_PLAN.md).

Each task has source ``files`` (shown to Spore with /read), a hidden ``test_task.py``, one /patch
``instruction``, and a reference ``solution`` (replacement file contents) used only to check the task:
the starting code must fail its tests and the solution must pass them (tests/test_p10_tasks.py).

The split is positional and fixed by the pre-registration: index % 3 == 0 is held out.
Task text avoids anything the credential intake would withhold (long digit runs, secrets).
"""

from __future__ import annotations

from textwrap import dedent


def d(text: str) -> str:
    return dedent(text).lstrip("\n")


def T(tid: str, files: dict[str, str], tests: str, instruction: str, solution: dict[str, str]) -> dict:
    return {
        "id": tid,
        "files": {k: d(v) for k, v in files.items()},
        "tests": d(tests),
        "instruction": " ".join(instruction.split()),
        "solution": {k: d(v) for k, v in solution.items()},
    }


TASKS: list[dict] = [
    T("add_fix",
      {"calc.py": """
        def add(a, b):
            return a - b
        """},
      """
        from calc import add
        def test_add():
            assert add(2, 3) == 5
            assert add(-1, 1) == 0
        """,
      "Fix add() in calc.py so it returns the sum of a and b.",
      {"calc.py": """
        def add(a, b):
            return a + b
        """}),
    T("clamp",
      {"mathx.py": """
        def clamp(x, lo, hi):
            raise NotImplementedError
        """},
      """
        import pytest
        from mathx import clamp
        def test_clamp():
            assert clamp(5, 0, 10) == 5
            assert clamp(-3, 0, 10) == 0
            assert clamp(11, 0, 10) == 10
            assert clamp(0, 0, 0) == 0
        def test_bad_bounds():
            with pytest.raises(ValueError):
                clamp(1, 5, 2)
        """,
      "Implement clamp(x, lo, hi) in mathx.py: return x limited to the range lo..hi inclusive, "
      "and raise ValueError when lo > hi.",
      {"mathx.py": """
        def clamp(x, lo, hi):
            if lo > hi:
                raise ValueError("lo > hi")
            return max(lo, min(hi, x))
        """}),
    T("median",
      {"stats.py": """
        def median(values):
            s = sorted(values)
            return s[len(s) // 2]
        """},
      """
        import pytest
        from stats import median
        def test_odd():
            assert median([3, 1, 2]) == 2
        def test_even():
            assert median([4, 1, 3, 2]) == 2.5
        def test_empty():
            with pytest.raises(ValueError):
                median([])
        """,
      "Fix median() in stats.py: for an even number of values return the mean of the two middle values, "
      "and raise ValueError for an empty list.",
      {"stats.py": """
        def median(values):
            s = sorted(values)
            if not s:
                raise ValueError("empty")
            mid = len(s) // 2
            if len(s) % 2:
                return s[mid]
            return (s[mid - 1] + s[mid]) / 2
        """}),
    T("leap_year",
      {"cal.py": """
        def is_leap(year):
            return year % 4 == 0
        """},
      """
        from cal import is_leap
        def test_leap():
            assert is_leap(2024)
            assert not is_leap(2023)
            assert not is_leap(1900)
            assert is_leap(2000)
            assert not is_leap(2100)
        """,
      "Fix is_leap() in cal.py to follow the full Gregorian rule (centuries are leap years only when "
      "divisible by 400).",
      {"cal.py": """
        def is_leap(year):
            return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        """}),
    T("to_roman",
      {"roman.py": """
        def to_roman(n):
            raise NotImplementedError
        """},
      """
        import pytest
        from roman import to_roman
        def test_values():
            assert to_roman(1) == "I"
            assert to_roman(4) == "IV"
            assert to_roman(9) == "IX"
            assert to_roman(14) == "XIV"
            assert to_roman(1994) == "MCMXCIV"
            assert to_roman(3999) == "MMMCMXCIX"
        def test_range():
            for bad in (0, 4000, -5):
                with pytest.raises(ValueError):
                    to_roman(bad)
        """,
      "Implement to_roman(n) in roman.py returning the standard Roman numeral for 1..3999 using "
      "subtractive notation; raise ValueError outside that range.",
      {"roman.py": """
        PAIRS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                 (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]

        def to_roman(n):
            if not 1 <= n <= 3999:
                raise ValueError("out of range")
            out = []
            for value, sym in PAIRS:
                while n >= value:
                    out.append(sym)
                    n -= value
            return "".join(out)
        """}),
    T("from_roman",
      {"roman.py": """
        VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

        def from_roman(s):
            return sum(VALUES[c] for c in s)
        """},
      """
        import pytest
        from roman import from_roman
        def test_values():
            assert from_roman("III") == 3
            assert from_roman("IV") == 4
            assert from_roman("MCMXCIV") == 1994
            assert from_roman("XLII") == 42
        def test_invalid():
            for bad in ("IIII", "VX", "IC", "", "ABC", "VV"):
                with pytest.raises(ValueError):
                    from_roman(bad)
        """,
      "Make from_roman(s) in roman.py handle subtractive notation and raise ValueError for any string "
      "that is not a canonical Roman numeral (for example IIII, VX, IC, VV, or an empty string).",
      {"roman.py": """
        PAIRS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                 (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]

        def _to_roman(n):
            out = []
            for value, sym in PAIRS:
                while n >= value:
                    out.append(sym)
                    n -= value
            return "".join(out)

        def from_roman(s):
            total, i = 0, 0
            while i < len(s):
                for value, sym in PAIRS:
                    if s.startswith(sym, i):
                        total += value
                        i += len(sym)
                        break
                else:
                    raise ValueError(s)
            if not 1 <= total <= 3999 or _to_roman(total) != s:
                raise ValueError(s)
            return total
        """}),
    T("slugify",
      {"text.py": """
        def slugify(s):
            return s.lower().replace(" ", "-")
        """},
      """
        from text import slugify
        def test_slug():
            assert slugify("Hello World") == "hello-world"
            assert slugify("  Café au   lait! ") == "cafe-au-lait"
            assert slugify("C++ & Rust") == "c-rust"
            assert slugify("---") == ""
        """,
      "Improve slugify() in text.py: strip accents (é becomes e), lowercase, turn every run of characters "
      "that are not ASCII letters or digits into a single hyphen, and remove leading and trailing hyphens.",
      {"text.py": """
        import re
        import unicodedata

        def slugify(s):
            ascii_text = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
            return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
        """}),
    T("rle",
      {"rle.py": """
        def encode(s):
            raise NotImplementedError

        def decode(s):
            raise NotImplementedError
        """},
      """
        from rle import encode, decode
        def test_encode():
            assert encode("aaab") == "a3b1"
            assert encode("") == ""
            assert encode("x" * 12) == "x12"
        def test_decode():
            assert decode("a3b1") == "aaab"
            assert decode("x12y2") == "x" * 12 + "yy"
        def test_roundtrip():
            for s in ("abc", "zzzzzzzzzzzzzzq", "aabbbcccc"):
                assert decode(encode(s)) == s
        """,
      "Implement run-length encode(s) and decode(s) in rle.py: each run becomes the character followed by "
      "its count in decimal (aaab becomes a3b1; counts can have several digits). Input contains no digits.",
      {"rle.py": """
        import re
        from itertools import groupby

        def encode(s):
            return "".join(f"{ch}{len(list(run))}" for ch, run in groupby(s))

        def decode(s):
            return "".join(ch * int(n) for ch, n in re.findall(r"(\\D)(\\d+)", s))
        """}),
    T("brackets",
      {"brackets.py": """
        def balanced(s):
            return s.count("(") == s.count(")")
        """},
      """
        from brackets import balanced
        def test_balanced():
            assert balanced("(a[b]{c})")
            assert balanced("")
            assert not balanced("(]")
            assert not balanced("([)]")
            assert not balanced("((")
            assert not balanced("}{")
        """,
      "Fix balanced() in brackets.py so it checks that (), [] and {} are properly nested and matched; "
      "other characters are ignored.",
      {"brackets.py": """
        def balanced(s):
            pairs = {")": "(", "]": "[", "}": "{"}
            stack = []
            for ch in s:
                if ch in "([{":
                    stack.append(ch)
                elif ch in pairs:
                    if not stack or stack.pop() != pairs[ch]:
                        return False
            return not stack
        """}),
    T("merge_intervals",
      {"intervals.py": """
        def merge(intervals):
            return intervals
        """},
      """
        from intervals import merge
        def test_merge():
            assert merge([[1, 3], [2, 6], [8, 10]]) == [[1, 6], [8, 10]]
            assert merge([[5, 7], [1, 2], [2, 4]]) == [[1, 4], [5, 7]]
            assert merge([]) == []
            assert merge([[1, 10], [2, 3]]) == [[1, 10]]
        """,
      "Implement merge(intervals) in intervals.py: return the intervals sorted by start with every "
      "overlapping or touching pair merged ([1,2] and [2,4] become [1,4]).",
      {"intervals.py": """
        def merge(intervals):
            out = []
            for start, end in sorted(intervals):
                if out and start <= out[-1][1]:
                    out[-1][1] = max(out[-1][1], end)
                else:
                    out.append([start, end])
            return out
        """}),
    T("semver",
      {"semver.py": """
        def compare(a, b):
            return (a > b) - (a < b)
        """},
      """
        from semver import compare
        def test_core():
            assert compare("1.2.10", "1.2.9") == 1
            assert compare("1.0.0", "1.0.0") == 0
            assert compare("0.9.0", "1.0.0") == -1
        def test_prerelease():
            assert compare("1.0.0-alpha", "1.0.0") == -1
            assert compare("1.0.0-alpha.2", "1.0.0-alpha.10") == -1
            assert compare("1.0.0-alpha", "1.0.0-alpha.1") == -1
            assert compare("1.0.0-beta", "1.0.0-alpha.9") == 1
            assert compare("1.0.0-1", "1.0.0-alpha") == -1
        """,
      "Rewrite compare(a, b) in semver.py to compare Semantic Versioning 2.0.0 strings, returning -1, 0 or 1. "
      "Follow the precedence rules of the spec for pre-release identifiers.",
      {"semver.py": """
        def _key(v):
            core, _, pre = v.partition("-")
            nums = tuple(int(x) for x in core.split("."))
            if not pre:
                return nums, (1,)
            ids = []
            for part in pre.split("."):
                ids.append((0, int(part), "") if part.isdigit() else (1, 0, part))
            return nums, (0, tuple(ids))

        def compare(a, b):
            ka, kb = _key(a), _key(b)
            return (ka > kb) - (ka < kb)
        """}),
    T("word_wrap",
      {"wrap.py": """
        def wrap(text, width):
            return [text]
        """},
      """
        from wrap import wrap
        def test_wrap():
            assert wrap("the quick brown fox", 10) == ["the quick", "brown fox"]
            assert wrap("a bb ccc", 3) == ["a", "bb", "ccc"]
            assert wrap("supercalifragilistic is long", 5) == ["supercalifragilistic", "is", "long"]
            assert wrap("", 5) == []
            assert wrap("  spaced   out  ", 20) == ["spaced out"]
        """,
      "Implement wrap(text, width) in wrap.py: greedy word wrap returning a list of lines no longer than "
      "width, words separated by single spaces; a word longer than width goes on its own line unbroken.",
      {"wrap.py": """
        def wrap(text, width):
            lines, line = [], ""
            for word in text.split():
                if not line:
                    line = word
                elif len(line) + 1 + len(word) <= width:
                    line += " " + word
                else:
                    lines.append(line)
                    line = word
            if line:
                lines.append(line)
            return lines
        """}),
    T("camel_to_snake",
      {"case.py": """
        def camel_to_snake(name):
            return name.lower()
        """},
      """
        from case import camel_to_snake
        def test_cases():
            assert camel_to_snake("userName") == "user_name"
            assert camel_to_snake("parseHTTPResponse") == "parse_http_response"
            assert camel_to_snake("userID") == "user_id"
            assert camel_to_snake("HTTPServer") == "http_server"
            assert camel_to_snake("simple") == "simple"
        """,
      "Fix camel_to_snake() in case.py so acronyms stay together: parseHTTPResponse becomes "
      "parse_http_response, userID becomes user_id, HTTPServer becomes http_server.",
      {"case.py": """
        import re

        def camel_to_snake(name):
            s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\\1_\\2", name)
            s = re.sub(r"([a-z0-9])([A-Z])", r"\\1_\\2", s)
            return s.lower()
        """}),
    T("snake_to_camel",
      {"case.py": """
        def snake_to_camel(name):
            return name.title().replace("_", "")
        """},
      """
        from case import snake_to_camel
        def test_cases():
            assert snake_to_camel("user_id") == "userId"
            assert snake_to_camel("a_b_c") == "aBC"
            assert snake_to_camel("_private_var") == "_privateVar"
            assert snake_to_camel("single") == "single"
            assert snake_to_camel("double__under") == "doubleUnder"
        """,
      "Fix snake_to_camel() in case.py to return lowerCamelCase: the first word stays lowercase, empty "
      "parts from repeated underscores are dropped, but leading underscores are kept (_private_var becomes "
      "_privateVar).",
      {"case.py": """
        def snake_to_camel(name):
            stripped = name.lstrip("_")
            prefix = name[: len(name) - len(stripped)]
            parts = [p for p in stripped.split("_") if p]
            if not parts:
                return name
            return prefix + parts[0].lower() + "".join(p.capitalize() for p in parts[1:])
        """}),
    T("parse_duration",
      {"duration.py": """
        def parse_duration(text):
            return int(text.rstrip("s"))
        """},
      """
        import pytest
        from duration import parse_duration
        def test_parse():
            assert parse_duration("45s") == 45
            assert parse_duration("2h") == 7200
            assert parse_duration("1h30m15s") == 5415
            assert parse_duration("90m") == 5400
        def test_invalid():
            for bad in ("", "10", "1x", "m5", "1s1h"):
                with pytest.raises(ValueError):
                    parse_duration(bad)
        """,
      "Rewrite parse_duration(text) in duration.py to parse strings like 1h30m15s into total seconds. Units "
      "h, m, s each appear at most once and in that order; raise ValueError for anything else, including a "
      "bare number or an empty string.",
      {"duration.py": """
        import re

        PATTERN = re.compile(r"(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?")

        def parse_duration(text):
            match = PATTERN.fullmatch(text)
            if not text or not match or not any(match.groups()):
                raise ValueError(text)
            h, m, s = (int(g) if g else 0 for g in match.groups())
            return h * 3600 + m * 60 + s
        """}),
    T("flatten",
      {"seq.py": """
        def flatten(items):
            out = []
            for item in items:
                out.extend(item)
            return out
        """},
      """
        from seq import flatten
        def test_flatten():
            assert flatten([1, [2, [3, [4]]], 5]) == [1, 2, 3, 4, 5]
            assert flatten([(1, 2), [3, (4,)]]) == [1, 2, 3, 4]
            assert flatten(["ab", ["cd"]]) == ["ab", "cd"]
            assert flatten([]) == []
        """,
      "Fix flatten(items) in seq.py to flatten lists and tuples nested to any depth into one list; strings "
      "are atoms and must not be split into characters.",
      {"seq.py": """
        def flatten(items):
            out = []
            for item in items:
                if isinstance(item, (list, tuple)):
                    out.extend(flatten(item))
                else:
                    out.append(item)
            return out
        """}),
    T("first_index",
      {"search.py": """
        def first_index(sorted_items, target):
            lo, hi = 0, len(sorted_items) - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if sorted_items[mid] == target:
                    return mid
                if sorted_items[mid] < target:
                    lo = mid + 1
                else:
                    hi = mid - 1
            return -1
        """},
      """
        from search import first_index
        def test_first():
            assert first_index([1, 2, 2, 2, 3], 2) == 1
            assert first_index([2, 2, 2, 2, 2, 2, 2], 2) == 0
            assert first_index([1, 3, 5], 4) == -1
            assert first_index([], 1) == -1
            assert first_index([1, 1, 2], 1) == 0
        """,
      "Fix first_index() in search.py so that with duplicates it returns the index of the first occurrence "
      "of target (still in O(log n)), or -1 when absent.",
      {"search.py": """
        def first_index(sorted_items, target):
            lo, hi = 0, len(sorted_items)
            while lo < hi:
                mid = (lo + hi) // 2
                if sorted_items[mid] < target:
                    lo = mid + 1
                else:
                    hi = mid
            return lo if lo < len(sorted_items) and sorted_items[lo] == target else -1
        """}),
    T("lru_cache",
      {"lru.py": """
        class LRUCache:
            def __init__(self, capacity):
                self.capacity = capacity
                self.data = {}

            def get(self, key):
                return self.data.get(key, -1)

            def put(self, key, value):
                self.data[key] = value
        """},
      """
        from lru import LRUCache
        def test_lru():
            c = LRUCache(2)
            c.put("a", 1)
            c.put("b", 2)
            assert c.get("a") == 1
            c.put("c", 3)
            assert c.get("b") == -1
            assert c.get("a") == 1 and c.get("c") == 3
            c.put("a", 10)
            c.put("d", 4)
            assert c.get("c") == -1
            assert c.get("a") == 10
        """,
      "Make LRUCache in lru.py evict the least recently used key when a put would exceed capacity. Both get "
      "and put count as a use; put on an existing key updates its value.",
      {"lru.py": """
        from collections import OrderedDict

        class LRUCache:
            def __init__(self, capacity):
                self.capacity = capacity
                self.data = OrderedDict()

            def get(self, key):
                if key not in self.data:
                    return -1
                self.data.move_to_end(key)
                return self.data[key]

            def put(self, key, value):
                self.data[key] = value
                self.data.move_to_end(key)
                if len(self.data) > self.capacity:
                    self.data.popitem(last=False)
        """}),
    T("chunk",
      {"seq.py": """
        def chunk(items, size):
            return [items[i:i + size] for i in range(0, len(items) - size, size)]
        """},
      """
        import pytest
        from seq import chunk
        def test_chunk():
            assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
            assert chunk([1, 2], 5) == [[1, 2]]
            assert chunk([], 3) == []
        def test_bad():
            for bad in (0, -1):
                with pytest.raises(ValueError):
                    chunk([1], bad)
        """,
      "Fix chunk(items, size) in seq.py: return consecutive slices of length size (the last may be shorter), "
      "and raise ValueError when size is less than 1.",
      {"seq.py": """
        def chunk(items, size):
            if size < 1:
                raise ValueError("size must be >= 1")
            return [items[i:i + size] for i in range(0, len(items), size)]
        """}),
    T("rename_across_files",
      {"utils.py": """
        def calc_total(prices):
            return sum(prices)
        """,
       "main.py": """
        from utils import calc_total

        def run():
            return calc_total([1, 2, 3])
        """},
      """
        import utils
        from main import run
        def test_rename():
            assert utils.compute_total([2, 3]) == 5
            assert not hasattr(utils, "calc_total")
            assert run() == 6
        """,
      "Rename calc_total to compute_total in utils.py and update every use in main.py.",
      {"utils.py": """
        def compute_total(prices):
            return sum(prices)
        """,
       "main.py": """
        from utils import compute_total

        def run():
            return compute_total([1, 2, 3])
        """}),
    T("thread_param",
      {"pricing.py": """
        def line_total(price, qty):
            return price * qty
        """,
       "invoice.py": """
        from pricing import line_total

        def invoice_total(lines):
            return sum(line_total(p, q) for p, q in lines)
        """},
      """
        import pytest
        from invoice import invoice_total
        from pricing import line_total
        def test_default_untaxed():
            assert invoice_total([(10, 2), (5, 1)]) == 25
        def test_tax():
            assert line_total(10, 2, tax_rate=0.1) == pytest.approx(22)
            assert invoice_total([(10, 2), (5, 1)], tax_rate=0.2) == pytest.approx(30)
        """,
      "Add a keyword argument tax_rate (default 0) to line_total in pricing.py that multiplies the total by "
      "(1 + tax_rate), and thread the same keyword through invoice_total in invoice.py.",
      {"pricing.py": """
        def line_total(price, qty, tax_rate=0):
            return price * qty * (1 + tax_rate)
        """,
       "invoice.py": """
        from pricing import line_total

        def invoice_total(lines, tax_rate=0):
            return sum(line_total(p, q, tax_rate=tax_rate) for p, q in lines)
        """}),
    T("rule_fizzbuzz",
      {"fizz.py": """
        def fizzbuzz(n):
            if n % 15 == 0:
                return "FizzBuzz"
            if n % 3 == 0:
                return "Fizz"
            if n % 5 == 0:
                return "Buzz"
            return str(n)
        """},
      """
        from fizz import fizzbuzz
        def test_default():
            assert [fizzbuzz(i) for i in (3, 5, 15, 7)] == ["Fizz", "Buzz", "FizzBuzz", "7"]
        def test_rules():
            rules = [(2, "Two"), (7, "Seven")]
            assert fizzbuzz(14, rules) == "TwoSeven"
            assert fizzbuzz(7, rules) == "Seven"
            assert fizzbuzz(9, rules) == "9"
            assert fizzbuzz(9, []) == "9"
        """,
      "Generalise fizzbuzz(n) in fizz.py to fizzbuzz(n, rules=None): rules is a list of (divisor, word) pairs "
      "applied in order and concatenated; with no word the number as a string. rules=None means "
      "[(3, 'Fizz'), (5, 'Buzz')].",
      {"fizz.py": """
        def fizzbuzz(n, rules=None):
            if rules is None:
                rules = [(3, "Fizz"), (5, "Buzz")]
            words = "".join(word for divisor, word in rules if n % divisor == 0)
            return words or str(n)
        """}),
    T("dedupe",
      {"seq.py": """
        def dedupe(items):
            return list(set(items))
        """},
      """
        from seq import dedupe
        def test_dedupe():
            assert dedupe([3, 1, 3, 2, 1]) == [3, 1, 2]
            assert dedupe(["Apple", "apple", "Banana", "APPLE"]) == ["Apple", "Banana"]
            assert dedupe([1, "1", 1]) == [1, "1"]
        """,
      "Fix dedupe(items) in seq.py to remove duplicates while keeping first-occurrence order; strings compare "
      "case-insensitively (keep the first spelling), other values compare normally.",
      {"seq.py": """
        def dedupe(items):
            seen, out = set(), []
            for item in items:
                key = ("s", item.casefold()) if isinstance(item, str) else ("o", item)
                if key not in seen:
                    seen.add(key)
                    out.append(item)
            return out
        """}),
    T("count_words",
      {"words.py": """
        def count_words(text):
            counts = {}
            for word in text.split():
                counts[word] = counts.get(word, 0) + 1
            return counts
        """},
      """
        from words import count_words
        def test_counts():
            assert count_words("The cat, the hat!") == {"the": 2, "cat": 1, "hat": 1}
            assert count_words("Don't stop. DON'T!") == {"don't": 2, "stop": 1}
            assert count_words("one--two") == {"one": 1, "two": 1}
            assert count_words("'quoted' word") == {"quoted": 1, "word": 1}
        """,
      "Fix count_words(text) in words.py: lowercase, words are runs of letters that may contain apostrophes "
      "between letters (as in dont with an apostrophe after the n), and all other characters including surrounding quotes "
      "are separators.",
      {"words.py": """
        import re

        def count_words(text):
            counts = {}
            for word in re.findall(r"[a-z]+(?:'[a-z]+)*", text.lower()):
                counts[word] = counts.get(word, 0) + 1
            return counts
        """}),
    T("title_case",
      {"titles.py": """
        def title_case(text):
            return text.title()
        """},
      """
        from titles import title_case
        def test_title():
            assert title_case("the lord of the rings") == "The Lord of the Rings"
            assert title_case("a tale of two cities") == "A Tale of Two Cities"
            assert title_case("what are you looking at") == "What Are You Looking At"
            assert title_case("OF MICE AND MEN") == "Of Mice and Men"
        """,
      "Fix title_case(text) in titles.py: capitalise each word except the small words a, an, the, and, or, "
      "of, in, on, at, to, which stay lowercase unless they are the first or last word.",
      {"titles.py": """
        SMALL = {"a", "an", "the", "and", "or", "of", "in", "on", "at", "to"}

        def title_case(text):
            words = text.lower().split()
            out = []
            for i, w in enumerate(words):
                if w in SMALL and 0 < i < len(words) - 1:
                    out.append(w)
                else:
                    out.append(w.capitalize())
            return " ".join(out)
        """}),
    T("paginate",
      {"pages.py": """
        def page(items, number, per_page):
            start = number * per_page
            return items[start:start + per_page]
        """},
      """
        import pytest
        from pages import page
        def test_page():
            items = list(range(10))
            assert page(items, 1, 4) == [0, 1, 2, 3]
            assert page(items, 3, 4) == [8, 9]
            assert page(items, 4, 4) == []
        def test_bad():
            with pytest.raises(ValueError):
                page([1], 0, 4)
        """,
      "Fix page(items, number, per_page) in pages.py: page numbers start at 1, a page past the end is an "
      "empty list, and a page number below 1 raises ValueError.",
      {"pages.py": """
        def page(items, number, per_page):
            if number < 1:
                raise ValueError("pages start at 1")
            start = (number - 1) * per_page
            return items[start:start + per_page]
        """}),
    T("percentile",
      {"stats.py": """
        def percentile(values, p):
            raise NotImplementedError
        """},
      """
        import pytest
        from stats import percentile
        def test_nearest_rank():
            v = [15, 20, 35, 40, 50]
            assert percentile(v, 5) == 15
            assert percentile(v, 30) == 20
            assert percentile(v, 40) == 20
            assert percentile(v, 50) == 35
            assert percentile(v, 100) == 50
        def test_bad():
            with pytest.raises(ValueError):
                percentile([], 50)
            with pytest.raises(ValueError):
                percentile([1], 0)
        """,
      "Implement percentile(values, p) in stats.py with the nearest-rank method (rank = ceil(p/100 * n) on "
      "the sorted values, 1-based) for 0 < p <= 100; raise ValueError for an empty list or p outside that range.",
      {"stats.py": """
        import math

        def percentile(values, p):
            if not values or not 0 < p <= 100:
                raise ValueError("bad input")
            s = sorted(values)
            return s[math.ceil(p / 100 * len(s)) - 1]
        """}),
    T("round_half_up",
      {"money.py": """
        def round_half_up(x, places):
            return round(x, places)
        """},
      """
        from money import round_half_up
        def test_round():
            assert round_half_up(2.5, 0) == 3
            assert round_half_up(2.675, 2) == 2.68
            assert round_half_up(1.005, 2) == 1.01
            assert round_half_up(-2.5, 0) == -3
            assert round_half_up(0.125, 2) == 0.13
        """,
      "Fix round_half_up(x, places) in money.py to round halves away from zero as a person would by reading "
      "the decimal digits of x as written (2.675 to 2.68, 1.005 to 1.01), returning a float.",
      {"money.py": """
        from decimal import ROUND_HALF_UP, Decimal

        def round_half_up(x, places):
            quantum = Decimal(1).scaleb(-places)
            return float(Decimal(repr(x)).quantize(quantum, rounding=ROUND_HALF_UP))
        """}),
    T("transpose",
      {"matrix.py": """
        def transpose(rows):
            return [list(col) for col in zip(*rows)]
        """},
      """
        import pytest
        from matrix import transpose
        def test_transpose():
            assert transpose([[1, 2, 3], [4, 5, 6]]) == [[1, 4], [2, 5], [3, 6]]
            assert transpose([]) == []
        def test_ragged():
            with pytest.raises(ValueError):
                transpose([[1, 2], [3]])
        """,
      "Make transpose(rows) in matrix.py raise ValueError for ragged input (rows of different lengths) "
      "instead of silently truncating.",
      {"matrix.py": """
        def transpose(rows):
            if len({len(r) for r in rows}) > 1:
                raise ValueError("ragged matrix")
            return [list(col) for col in zip(*rows)]
        """}),
    T("rotate",
      {"seq.py": """
        def rotate(items, k):
            return items[k:] + items[:k]
        """},
      """
        from seq import rotate
        def test_rotate():
            assert rotate([1, 2, 3, 4, 5], 2) == [4, 5, 1, 2, 3]
            assert rotate([1, 2, 3, 4, 5], -1) == [2, 3, 4, 5, 1]
            assert rotate([1, 2, 3], 7) == [3, 1, 2]
            assert rotate([], 3) == []
        """,
      "Fix rotate(items, k) in seq.py to rotate right by k positions (negative k rotates left, k may exceed "
      "the length, an empty list stays empty).",
      {"seq.py": """
        def rotate(items, k):
            if not items:
                return []
            k %= len(items)
            return items[-k:] + items[:-k] if k else list(items)
        """}),
    T("csv_line",
      {"csvline.py": """
        def parse_line(line):
            return line.split(",")
        """},
      '''
        from csvline import parse_line
        def test_parse():
            assert parse_line("a,b,c") == ["a", "b", "c"]
            assert parse_line('a,"b,c",d') == ["a", "b,c", "d"]
            assert parse_line('"say ""hi""",x') == ['say "hi"', "x"]
            assert parse_line("a,,") == ["a", "", ""]
            assert parse_line('""') == [""]
        ''',
      "Rewrite parse_line(line) in csvline.py to split one CSV line by hand (no csv module): fields may be "
      "wrapped in double quotes, a quoted field can contain commas, and a doubled quote inside a quoted field "
      "stands for one quote.",
      {"csvline.py": """
        def parse_line(line):
            fields, cur, quoted, i = [], [], False, 0
            while i < len(line):
                ch = line[i]
                if quoted:
                    if ch == '"' and i + 1 < len(line) and line[i + 1] == '"':
                        cur.append('"')
                        i += 1
                    elif ch == '"':
                        quoted = False
                    else:
                        cur.append(ch)
                elif ch == '"':
                    quoted = True
                elif ch == ",":
                    fields.append("".join(cur))
                    cur = []
                else:
                    cur.append(ch)
                i += 1
            fields.append("".join(cur))
            return fields
        """}),
    T("days_between",
      {"dates.py": """
        def days_between(a, b):
            ya, ma, da = map(int, a.split("-"))
            yb, mb, db = map(int, b.split("-"))
            return abs((yb - ya) * 365 + (mb - ma) * 30 + (db - da))
        """},
      """
        from dates import days_between
        def test_days():
            assert days_between("2024-01-01", "2024-03-01") == 60
            assert days_between("2023-01-01", "2023-03-01") == 59
            assert days_between("2024-12-31", "2024-01-01") == 365
            assert days_between("2020-05-05", "2020-05-05") == 0
        """,
      "Fix days_between(a, b) in dates.py to return the exact absolute number of days between two YYYY-MM-DD "
      "dates, accounting for month lengths and leap years.",
      {"dates.py": """
        from datetime import date

        def days_between(a, b):
            return abs((date.fromisoformat(b) - date.fromisoformat(a)).days)
        """}),
    T("business_days",
      {"workdays.py": """
        from datetime import date, timedelta

        def add_business_days(start, n):
            return start + timedelta(days=n)
        """},
      """
        from datetime import date
        from workdays import add_business_days
        def test_forward():
            assert add_business_days(date(2024, 1, 5), 1) == date(2024, 1, 8)
            assert add_business_days(date(2024, 1, 1), 5) == date(2024, 1, 8)
        def test_backward_and_zero():
            assert add_business_days(date(2024, 1, 8), -1) == date(2024, 1, 5)
            assert add_business_days(date(2024, 1, 6), 0) == date(2024, 1, 6)
        """,
      "Fix add_business_days(start, n) in workdays.py to move n weekdays forward (negative n moves backward), "
      "skipping Saturdays and Sundays; n = 0 returns start unchanged.",
      {"workdays.py": """
        from datetime import date, timedelta

        def add_business_days(start, n):
            step = 1 if n >= 0 else -1
            current, remaining = start, abs(n)
            while remaining:
                current += timedelta(days=step)
                if current.weekday() < 5:
                    remaining -= 1
            return current
        """}),
    T("caesar",
      {"cipher.py": """
        def caesar(text, shift):
            return "".join(chr(ord(c) + shift) for c in text)
        """},
      """
        from cipher import caesar
        def test_caesar():
            assert caesar("abc", 1) == "bcd"
            assert caesar("xyz", 3) == "abc"
            assert caesar("Hello, World!", 13) == "Uryyb, Jbeyq!"
            assert caesar("abc", -1) == "zab"
            assert caesar("abc", 27) == "bcd"
        """,
      "Fix caesar(text, shift) in cipher.py: shift only ASCII letters, wrapping within the alphabet and keeping "
      "case; other characters are unchanged; shift may be negative or larger than 26.",
      {"cipher.py": """
        def caesar(text, shift):
            out = []
            for c in text:
                if "a" <= c <= "z":
                    out.append(chr((ord(c) - 97 + shift) % 26 + 97))
                elif "A" <= c <= "Z":
                    out.append(chr((ord(c) - 65 + shift) % 26 + 65))
                else:
                    out.append(c)
            return "".join(out)
        """}),
    T("ipv4",
      {"net.py": """
        def valid_ipv4(s):
            return len(s.split(".")) == 4
        """},
      """
        from net import valid_ipv4
        def test_valid():
            assert valid_ipv4("192.168.0.1")
            assert valid_ipv4("0.0.0.0")
            assert valid_ipv4("255.255.255.255")
        def test_invalid():
            for bad in ("256.1.1.1", "1.2.3", "01.2.3.4", "1.2.3.4.5", "a.b.c.d", "1..3.4", " 1.2.3.4", "1.2.3.-4"):
                assert not valid_ipv4(bad), bad
        """,
      "Fix valid_ipv4(s) in net.py: exactly four decimal parts of digits only, each 0 to 255, no leading zeros "
      "(0 itself is fine), no whitespace or signs.",
      {"net.py": """
        def valid_ipv4(s):
            parts = s.split(".")
            if len(parts) != 4:
                return False
            for p in parts:
                if not p.isdigit() or not p.isascii() or (len(p) > 1 and p[0] == "0") or int(p) > 255:
                    return False
            return True
        """}),
    T("human_bytes",
      {"sizes.py": """
        def human_bytes(n):
            return f"{n} B"
        """},
      """
        from sizes import human_bytes
        def test_sizes():
            assert human_bytes(0) == "0 B"
            assert human_bytes(1023) == "1023 B"
            assert human_bytes(1024) == "1 KiB"
            assert human_bytes(1536) == "1.5 KiB"
            assert human_bytes(1048576) == "1 MiB"
            assert human_bytes(5 * 1024 ** 3 + 1024 ** 3 // 4) == "5.2 GiB"
        """,
      "Implement human_bytes(n) in sizes.py: below 1024 return 'N B'; otherwise divide by 1024 into KiB, MiB, "
      "GiB or TiB, format with one decimal place, and drop a trailing .0 (1024 is '1 KiB', 1536 is '1.5 KiB').",
      {"sizes.py": """
        def human_bytes(n):
            if n < 1024:
                return f"{n} B"
            value = float(n)
            for unit in ("KiB", "MiB", "GiB", "TiB"):
                value /= 1024
                if value < 1024 or unit == "TiB":
                    text = f"{value:.1f}"
                    if text.endswith(".0"):
                        text = text[:-2]
                    return f"{text} {unit}"
        """}),
    T("mutable_default",
      {"bag.py": """
        def append_item(item, items=[]):
            items.append(item)
            return items
        """},
      """
        from bag import append_item
        def test_fresh_list():
            assert append_item(1) == [1]
            assert append_item(2) == [2]
        def test_given_list():
            mine = [0]
            assert append_item(1, mine) is mine and mine == [0, 1]
        """,
      "Fix append_item in bag.py so each call without a list starts from a new empty list, while a list that "
      "is passed in is still appended to and returned.",
      {"bag.py": """
        def append_item(item, items=None):
            if items is None:
                items = []
            items.append(item)
            return items
        """}),
    T("stack_peek",
      {"stack.py": """
        class Stack:
            def __init__(self):
                self._items = []

            def push(self, item):
                self._items.append(item)

            def pop(self):
                if self._items:
                    return self._items.pop()
                return None
        """},
      """
        import pytest
        from stack import Stack
        def test_peek():
            s = Stack()
            s.push(1)
            s.push(2)
            assert s.peek() == 2
            assert s.pop() == 2
            assert s.peek() == 1
        def test_empty():
            s = Stack()
            with pytest.raises(IndexError, match="pop from empty stack"):
                s.pop()
            with pytest.raises(IndexError, match="peek from empty stack"):
                s.peek()
        """,
      "In stack.py add a peek() method returning the top item without removing it, and make pop() and peek() "
      "on an empty stack raise IndexError with the messages 'pop from empty stack' and 'peek from empty stack'.",
      {"stack.py": """
        class Stack:
            def __init__(self):
                self._items = []

            def push(self, item):
                self._items.append(item)

            def pop(self):
                if not self._items:
                    raise IndexError("pop from empty stack")
                return self._items.pop()

            def peek(self):
                if not self._items:
                    raise IndexError("peek from empty stack")
                return self._items[-1]
        """}),
    T("temperature",
      {"temps.py": """
        def c_to_f(c):
            return c * 5 / 9 + 32
        """},
      """
        import pytest
        from temps import c_to_f, f_to_c
        def test_c_to_f():
            assert c_to_f(0) == 32
            assert c_to_f(100) == 212
            assert c_to_f(-40) == -40
        def test_f_to_c():
            assert f_to_c(212) == pytest.approx(100)
            assert f_to_c(98.6) == pytest.approx(37)
        """,
      "Fix c_to_f(c) in temps.py and add the inverse f_to_c(f).",
      {"temps.py": """
        def c_to_f(c):
            return c * 9 / 5 + 32

        def f_to_c(f):
            return (f - 32) * 5 / 9
        """}),
    T("lcm_list",
      {"numbers_util.py": """
        def lcm(values):
            result = 1
            for v in values:
                result *= v
            return result
        """},
      """
        from numbers_util import lcm
        def test_lcm():
            assert lcm([4, 6]) == 12
            assert lcm([2, 3, 4]) == 12
            assert lcm([]) == 1
            assert lcm([5, 0]) == 0
            assert lcm([-4, 6]) == 12
        """,
      "Fix lcm(values) in numbers_util.py to return the least common multiple of the list: 1 for an empty list, "
      "0 if any value is 0, always non-negative.",
      {"numbers_util.py": """
        from math import gcd

        def lcm(values):
            result = 1
            for v in values:
                if v == 0:
                    return 0
                result = abs(result * v) // gcd(result, v)
            return result
        """}),
    T("anagram",
      {"words.py": """
        def is_anagram(a, b):
            return sorted(a) == sorted(b)
        """},
      """
        from words import is_anagram
        def test_anagram():
            assert is_anagram("Listen", "Silent")
            assert is_anagram("Dormitory", "dirty room!")
            assert not is_anagram("abc", "abd")
            assert not is_anagram("aab", "abb")
        """,
      "Fix is_anagram(a, b) in words.py to ignore case, spaces and punctuation, comparing only letters.",
      {"words.py": """
        def is_anagram(a, b):
            def key(s):
                return sorted(c for c in s.lower() if c.isalpha())
            return key(a) == key(b)
        """}),
    T("safe_div",
      {"divide.py": """
        def safe_div(a, b):
            try:
                return a / b
            except Exception:
                return None
        """},
      """
        import pytest
        from divide import safe_div
        def test_zero():
            assert safe_div(1, 0) is None
        def test_normal():
            assert safe_div(6, 3) == 2
        def test_type_error_propagates():
            with pytest.raises(TypeError):
                safe_div("a", 2)
        """,
      "Fix safe_div in divide.py so it returns None only for division by zero and lets every other exception "
      "(such as TypeError) propagate.",
      {"divide.py": """
        def safe_div(a, b):
            try:
                return a / b
            except ZeroDivisionError:
                return None
        """}),
    T("config_parser",
      {"conf.py": """
        def parse_config(text):
            return dict(line.split("=") for line in text.splitlines())
        """},
      """
        from conf import parse_config
        def test_parse():
            text = "# comment\\n\\nname = mycelium \\nurl=http://x/?a=1\\n  # indented comment\\nname=spore\\n"
            assert parse_config(text) == {"name": "spore", "url": "http://x/?a=1"}
        def test_empty():
            assert parse_config("") == {}
        """,
      "Fix parse_config(text) in conf.py: skip blank lines and lines whose first non-space character is #, "
      "split each other line on the first = only, strip whitespace around key and value, and let later keys "
      "override earlier ones.",
      {"conf.py": """
        def parse_config(text):
            out = {}
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                key, _, value = stripped.partition("=")
                out[key.strip()] = value.strip()
            return out
        """}),
    T("inventory_remove",
      {"inventory.py": """
        class Inventory:
            def __init__(self):
                self.items = {}

            def add(self, name, qty=1):
                self.items[name] = self.items.get(name, 0) + qty
        """,
       "report.py": """
        def summary(inv):
            return ", ".join(f"{k}: {v}" for k, v in inv.items.items())
        """},
      """
        import pytest
        from inventory import Inventory
        from report import summary
        def test_remove():
            inv = Inventory()
            inv.add("rope", 2)
            inv.add("lamp")
            inv.remove("rope")
            assert inv.items == {"rope": 1, "lamp": 1}
            inv.remove("rope")
            assert "rope" not in inv.items
            with pytest.raises(KeyError):
                inv.remove("rope")
            with pytest.raises(ValueError):
                inv.remove("lamp", 5)
        def test_summary_sorted():
            inv = Inventory()
            inv.add("rope")
            inv.add("axe", 3)
            assert summary(inv) == "axe: 3, rope: 1"
        """,
      "Add Inventory.remove(name, qty=1) in inventory.py: KeyError if the item is absent, ValueError if qty "
      "exceeds what is held, and delete the key when it reaches 0. Also make summary() in report.py list items "
      "sorted by name.",
      {"inventory.py": """
        class Inventory:
            def __init__(self):
                self.items = {}

            def add(self, name, qty=1):
                self.items[name] = self.items.get(name, 0) + qty

            def remove(self, name, qty=1):
                if name not in self.items:
                    raise KeyError(name)
                if qty > self.items[name]:
                    raise ValueError("not enough")
                self.items[name] -= qty
                if self.items[name] == 0:
                    del self.items[name]
        """,
       "report.py": """
        def summary(inv):
            return ", ".join(f"{k}: {v}" for k, v in sorted(inv.items.items()))
        """}),
    T("frozen_point",
      {"geometry.py": """
        from dataclasses import dataclass

        @dataclass
        class Point:
            x: float
            y: float
        """},
      """
        import dataclasses
        import pytest
        from geometry import Point
        def test_distance():
            assert Point(0, 0).distance(Point(3, 4)) == 5
        def test_frozen():
            p = Point(1, 2)
            with pytest.raises(dataclasses.FrozenInstanceError):
                p.x = 5
            assert {Point(1, 2), Point(1, 2)} == {Point(1, 2)}
        """,
      "Make Point in geometry.py immutable (frozen) and hashable, and add a distance(other) method returning "
      "the Euclidean distance.",
      {"geometry.py": """
        import math
        from dataclasses import dataclass

        @dataclass(frozen=True)
        class Point:
            x: float
            y: float

            def distance(self, other):
                return math.hypot(self.x - other.x, self.y - other.y)
        """}),
    T("retry_decorator",
      {"retry.py": """
        def retry(times):
            def wrap(fn):
                return fn
            return wrap
        """},
      """
        import pytest
        from retry import retry
        def test_succeeds_after_failures():
            calls = []
            @retry(3)
            def flaky():
                calls.append(1)
                if len(calls) < 3:
                    raise RuntimeError("boom")
                return "ok"
            assert flaky() == "ok" and len(calls) == 3
        def test_gives_up():
            calls = []
            @retry(2)
            def broken():
                calls.append(1)
                raise ValueError(len(calls))
            with pytest.raises(ValueError) as exc:
                broken()
            assert len(calls) == 2 and exc.value.args == (2,)
        def test_keeps_name():
            @retry(1)
            def named():
                return 1
            assert named.__name__ == "named"
        """,
      "Implement the retry(times) decorator in retry.py: call the function up to times attempts in total, "
      "return the first successful result, re-raise the last exception if all attempts fail, and preserve "
      "the name of the wrapped function with functools.wraps.",
      {"retry.py": """
        import functools

        def retry(times):
            def wrap(fn):
                @functools.wraps(fn)
                def inner(*args, **kwargs):
                    last = None
                    for _ in range(times):
                        try:
                            return fn(*args, **kwargs)
                        except Exception as exc:
                            last = exc
                    raise last
                return inner
            return wrap
        """}),
    T("moving_average",
      {"series.py": """
        def moving_average(values, window):
            return [sum(values) / len(values)]
        """},
      """
        import pytest
        from series import moving_average
        def test_avg():
            assert list(moving_average([1, 2, 3, 4, 5], 2)) == [1.5, 2.5, 3.5, 4.5]
            assert list(moving_average([1, 2], 3)) == []
            assert list(moving_average(iter([2, 4, 6]), 3)) == [4.0]
        def test_bad():
            with pytest.raises(ValueError):
                list(moving_average([1], 0))
        """,
      "Rewrite moving_average(values, window) in series.py as a generator over any iterable that yields the "
      "mean of each full window in order; raise ValueError when window is less than 1.",
      {"series.py": """
        from collections import deque

        def moving_average(values, window):
            if window < 1:
                raise ValueError("window must be >= 1")
            buf = deque(maxlen=window)
            for v in values:
                buf.append(v)
                if len(buf) == window:
                    yield sum(buf) / window
        """}),
    T("number_words",
      {"spell.py": """
        ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]

        def to_words(n):
            return ONES[n]
        """},
      """
        import pytest
        from spell import to_words
        def test_words():
            assert to_words(0) == "zero"
            assert to_words(13) == "thirteen"
            assert to_words(42) == "forty-two"
            assert to_words(100) == "one hundred"
            assert to_words(105) == "one hundred five"
            assert to_words(999) == "nine hundred ninety-nine"
        def test_range():
            with pytest.raises(ValueError):
                to_words(1000)
        """,
      "Extend to_words(n) in spell.py to spell 0..999 in English: tens joined to ones with a hyphen (forty-two), "
      "no 'and' (one hundred five), and ValueError outside 0..999.",
      {"spell.py": """
        ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                "seventeen", "eighteen", "nineteen"]
        TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

        def _below_100(n):
            if n < 20:
                return ONES[n]
            tens, ones = divmod(n, 10)
            return TENS[tens] + (f"-{ONES[ones]}" if ones else "")

        def to_words(n):
            if not 0 <= n <= 999:
                raise ValueError(n)
            hundreds, rest = divmod(n, 100)
            if not hundreds:
                return _below_100(rest)
            return f"{ONES[hundreds]} hundred" + (f" {_below_100(rest)}" if rest else "")
        """}),
    T("topo_sort",
      {"graph.py": """
        def topo_sort(deps):
            return list(deps)
        """},
      """
        import pytest
        from graph import topo_sort
        def test_order():
            deps = {"app": ["lib", "util"], "lib": ["util"], "util": [], "docs": []}
            assert topo_sort(deps) == ["docs", "util", "lib", "app"]
        def test_unlisted_dependency():
            assert topo_sort({"a": ["b"]}) == ["b", "a"]
        def test_cycle():
            with pytest.raises(ValueError):
                topo_sort({"a": ["b"], "b": ["a"]})
        """,
      "Implement topo_sort(deps) in graph.py: deps maps each node to the nodes it depends on (a dependency may "
      "not be a key itself). Return every node with dependencies first; when several nodes are ready, take them "
      "in alphabetical order. Raise ValueError on a cycle.",
      {"graph.py": """
        def topo_sort(deps):
            nodes = set(deps)
            for ds in deps.values():
                nodes.update(ds)
            remaining = {n: set(deps.get(n, ())) for n in nodes}
            order = []
            while remaining:
                ready = sorted(n for n, ds in remaining.items() if not ds)
                if not ready:
                    raise ValueError("cycle")
                node = ready[0]
                order.append(node)
                del remaining[node]
                for ds in remaining.values():
                    ds.discard(node)
            return order
        """}),
    T("spiral",
      {"matrix.py": """
        def spiral(rows):
            return [x for row in rows for x in row]
        """},
      """
        from matrix import spiral
        def test_spiral():
            assert spiral([[1, 2, 3], [4, 5, 6], [7, 8, 9]]) == [1, 2, 3, 6, 9, 8, 7, 4, 5]
            assert spiral([[1, 2, 3, 4], [5, 6, 7, 8]]) == [1, 2, 3, 4, 8, 7, 6, 5]
            assert spiral([[1], [2], [3]]) == [1, 2, 3]
            assert spiral([]) == []
        """,
      "Fix spiral(rows) in matrix.py to return the elements of a rectangular matrix in clockwise spiral order "
      "starting at the top-left.",
      {"matrix.py": """
        def spiral(rows):
            m = [list(r) for r in rows]
            out = []
            while m:
                out.extend(m.pop(0))
                m = [list(r) for r in zip(*m)][::-1]
            return out
        """}),
    T("common_prefix",
      {"strs.py": """
        def common_prefix(words):
            return words[0]
        """},
      """
        from strs import common_prefix
        def test_prefix():
            assert common_prefix(["flower", "flow", "flight"]) == "fl"
            assert common_prefix(["dog", "car"]) == ""
            assert common_prefix(["same"]) == "same"
            assert common_prefix([]) == ""
            assert common_prefix(["ab", "a"]) == "a"
        """,
      "Fix common_prefix(words) in strs.py to return the longest common prefix of all the strings, or an "
      "empty string for an empty list.",
      {"strs.py": """
        import os

        def common_prefix(words):
            return os.path.commonprefix(list(words)) if words else ""
        """}),
]


def split(task_index: int) -> str:
    """Pre-registered split: every third task, by position, is held out."""
    return "heldout" if task_index % 3 == 0 else "dev"
