"""P10-06b task set: 42 fresh Spore workspaces for the verify-repair confirmation (docs/INFERENCE_CONTROL_PLAN.md).

Written on 2026-12-19, after the first repair study and before any run on these tasks. None repeats a P10-02 task,
so a result here is not a rerun of data the mechanism was looked at on. Each instruction states the whole
behaviour the hidden tests check, so a failing test only reveals a mistake, never a hidden rule.
Same shape and checks as ``p10_tasks.py``: the starting code fails its tests and the solution passes them.
"""

from __future__ import annotations

from p10_tasks import T

TASKS: list[dict] = [
    T("palindrome",
      {"text.py": """
        def is_palindrome(s):
            return s == s[::-1]
        """},
      """
        from text import is_palindrome
        def test_palindrome():
            assert is_palindrome('A man, a plan, a canal: Panama')
            assert is_palindrome('No lemon, no melon')
            assert not is_palindrome('hello')
            assert is_palindrome('')
        """,
      "Make is_palindrome in text.py ignore case and every character that is not a letter or digit.",
      {"text.py": """
        def is_palindrome(s):
            kept = [c.lower() for c in s if c.isalnum()]
            return kept == kept[::-1]
        """}),
    T("int_to_base",
      {"bases.py": """
        def int_to_base(n, base):
            return bin(n)[2:]
        """},
      """
        import pytest
        from bases import int_to_base
        def test_bases():
            assert int_to_base(10, 2) == '1010'
            assert int_to_base(255, 16) == 'ff'
            assert int_to_base(0, 7) == '0'
            assert int_to_base(-35, 36) == '-z'
            assert int_to_base(36, 36) == '10'
        def test_bad_base():
            with pytest.raises(ValueError):
                int_to_base(5, 1)
            with pytest.raises(ValueError):
                int_to_base(5, 37)
        """,
      "Implement int_to_base(n, base) in bases.py for any base from 2 to 36 using digits 0-9 then lowercase a-z. "
      "Zero is '0', a negative number gets a leading '-', and a base outside 2..36 raises ValueError.",
      {"bases.py": """
        DIGITS = '0123456789abcdefghijklmnopqrstuvwxyz'

        def int_to_base(n, base):
            if not 2 <= base <= 36:
                raise ValueError('base must be 2..36')
            if n == 0:
                return '0'
            sign = '-' if n < 0 else ''
            n = abs(n)
            out = []
            while n:
                n, r = divmod(n, base)
                out.append(DIGITS[r])
            return sign + ''.join(reversed(out))
        """}),
    T("parse_bool",
      {"flags.py": """
        def parse_bool(s):
            return s == 'true'
        """},
      """
        import pytest
        from flags import parse_bool
        def test_true():
            for s in ['true', 'TRUE', ' yes ', '1', 'On']:
                assert parse_bool(s) is True
        def test_false():
            for s in ['false', 'No', '0', 'off ']:
                assert parse_bool(s) is False
        def test_bad():
            with pytest.raises(ValueError):
                parse_bool('maybe')
        """,
      "Make parse_bool in flags.py return True for true, yes, 1 or on and False for false, no, 0 or off, ignoring "
      "case and surrounding whitespace. Anything else raises ValueError.",
      {"flags.py": """
        def parse_bool(s):
            v = s.strip().lower()
            if v in ('true', 'yes', '1', 'on'):
                return True
            if v in ('false', 'no', '0', 'off'):
                return False
            raise ValueError(f'not a boolean: {s!r}')
        """}),
    T("normalize_path",
      {"paths.py": """
        def normalize(p):
            return p.replace('//', '/')
        """},
      """
        from paths import normalize
        def test_normalize():
            assert normalize('/a//b/./c/../d') == '/a/b/d'
            assert normalize('a/b/../../..') == '..'
            assert normalize('/../x') == '/x'
            assert normalize('') == '.'
            assert normalize('a/./') == 'a'
        """,
      "Make normalize(p) in paths.py collapse repeated slashes, drop '.' parts and resolve '..' against the part "
      "before it. An absolute path never goes above '/', a relative path keeps leading '..' parts, a trailing "
      "slash is dropped, and an empty result is '.'.",
      {"paths.py": """
        import posixpath

        def normalize(p):
            return posixpath.normpath(p) if p else '.'
        """}),
    T("digital_root",
      {"digits.py": """
        def digital_root(n):
            return sum(int(c) for c in str(n))
        """},
      """
        from digits import digital_root
        def test_root():
            assert digital_root(16) == 7
            assert digital_root(942) == 6
            assert digital_root(0) == 0
            assert digital_root(9) == 9
        """,
      "Make digital_root(n) in digits.py keep summing the digits of a non-negative integer until one digit is left.",
      {"digits.py": """
        def digital_root(n):
            while n >= 10:
                n = sum(int(c) for c in str(n))
            return n
        """}),
    T("histogram",
      {"stats.py": """
        def histogram(values, bins, lo, hi):
            return [len(values)] * bins
        """},
      """
        from stats import histogram
        def test_hist():
            assert histogram([0, 1, 2, 3, 4], 2, 0, 4) == [2, 3]
            assert histogram([0.5, 9.9, 10, 11, -1], 5, 0, 10) == [1, 0, 0, 0, 2]
            assert histogram([], 3, 0, 1) == [0, 0, 0]
        """,
      "Implement histogram(values, bins, lo, hi) in stats.py: count values into `bins` equal-width bins over [lo, hi]. "
      "A value equal to hi goes in the last bin; values below lo or above hi are ignored.",
      {"stats.py": """
        def histogram(values, bins, lo, hi):
            counts = [0] * bins
            width = (hi - lo) / bins
            for v in values:
                if v < lo or v > hi:
                    continue
                i = min(int((v - lo) / width), bins - 1)
                counts[i] += 1
            return counts
        """}),
    T("interleave",
      {"seqs.py": """
        def interleave(*lists):
            return [x for group in zip(*lists) for x in group]
        """},
      """
        from seqs import interleave
        def test_interleave():
            assert interleave([1, 2, 3], ['a', 'b']) == [1, 'a', 2, 'b', 3]
            assert interleave([1], [], [2, 3]) == [1, 2, 3]
            assert interleave() == []
        """,
      "Make interleave(*lists) in seqs.py take items round-robin and keep going with the longer lists after the "
      "shorter ones run out.",
      {"seqs.py": """
        def interleave(*lists):
            out = []
            longest = max((len(l) for l in lists), default=0)
            for i in range(longest):
                for l in lists:
                    if i < len(l):
                        out.append(l[i])
            return out
        """}),
    T("matmul",
      {"matrix.py": """
        def matmul(a, b):
            return [[x * y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]
        """},
      """
        import pytest
        from matrix import matmul
        def test_matmul():
            assert matmul([[1, 2], [3, 4]], [[5, 6], [7, 8]]) == [[19, 22], [43, 50]]
            assert matmul([[1, 2, 3]], [[1], [2], [3]]) == [[14]]
        def test_shape():
            with pytest.raises(ValueError):
                matmul([[1, 2]], [[1, 2]])
        """,
      "Make matmul(a, b) in matrix.py return the matrix product of two lists of rows, raising ValueError when the "
      "number of columns of a differs from the number of rows of b.",
      {"matrix.py": """
        def matmul(a, b):
            if not a or len(a[0]) != len(b):
                raise ValueError('shape mismatch')
            cols = len(b[0])
            return [[sum(row[k] * b[k][j] for k in range(len(b))) for j in range(cols)] for row in a]
        """}),
    T("word_freq",
      {"freq.py": """
        from collections import Counter

        def top_words(text, n):
            return [w for w, _ in Counter(text.split()).most_common(n)]
        """},
      """
        from freq import top_words
        def test_top():
            text = "The cat and the hat. A cat! The end, and so on."
            assert top_words(text, 3) == ['the', 'and', 'cat']
            assert top_words("b a c", 2) == ['a', 'b']
            assert top_words("don't stop, don't", 1) == ["don't"]
        """,
      "Make top_words(text, n) in freq.py return the n most frequent words, where a word is a run of letters and "
      "apostrophes, compared in lowercase. Ties are broken alphabetically.",
      {"freq.py": """
        import re
        from collections import Counter

        def top_words(text, n):
            counts = Counter(re.findall(r"[a-z']+", text.lower()))
            return [w for w, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]
        """}),
    T("format_duration",
      {"timefmt.py": """
        def format_duration(seconds):
            return f'{seconds}s'
        """},
      """
        from timefmt import format_duration
        def test_format():
            assert format_duration(3723) == '1h 2m 3s'
            assert format_duration(3600) == '1h'
            assert format_duration(61) == '1m 1s'
            assert format_duration(0) == '0s'
            assert format_duration(90061) == '25h 1m 1s'
        """,
      "Make format_duration(seconds) in timefmt.py render a whole number of seconds as hours, minutes and seconds "
      "like '1h 2m 3s', leaving out zero parts. Hours are not rolled into days, and 0 is '0s'.",
      {"timefmt.py": """
        def format_duration(seconds):
            h, rem = divmod(seconds, 3600)
            m, s = divmod(rem, 60)
            parts = [f'{v}{u}' for v, u in ((h, 'h'), (m, 'm'), (s, 's')) if v]
            return ' '.join(parts) or '0s'
        """}),
    T("parse_query",
      {"query.py": """
        def parse_query(qs):
            return dict(pair.split('=') for pair in qs.split('&'))
        """},
      """
        from query import parse_query
        def test_query():
            assert parse_query('a=1&b=2&a=3') == {'a': ['1', '3'], 'b': ['2']}
            assert parse_query('q=hello+world&x=%41%42') == {'q': ['hello world'], 'x': ['AB']}
            assert parse_query('flag&y=') == {'flag': [''], 'y': ['']}
            assert parse_query('') == {}
        """,
      "Make parse_query(qs) in query.py map each key to the list of its values in order. Decode percent escapes and "
      "'+' as a space; a key without '=' or with nothing after it gets the value ''; an empty string gives {}.",
      {"query.py": """
        from urllib.parse import unquote_plus

        def parse_query(qs):
            out = {}
            for pair in qs.split('&'):
                if not pair:
                    continue
                key, _, value = pair.partition('=')
                out.setdefault(unquote_plus(key), []).append(unquote_plus(value))
            return out
        """}),
    T("compress_ranges",
      {"ranges.py": """
        def compress(nums):
            return ','.join(str(n) for n in nums)
        """},
      """
        from ranges import compress
        def test_compress():
            assert compress([1, 2, 3, 5, 7, 8]) == '1-3,5,7-8'
            assert compress([5, 1, 2, 2, 3]) == '1-3,5'
            assert compress([]) == ''
            assert compress([-2, -1, 0]) == '-2-0'
        """,
      "Make compress(nums) in ranges.py sort the integers, drop duplicates, and join runs of consecutive numbers as "
      "'start-end' (single numbers alone), separated by commas.",
      {"ranges.py": """
        def compress(nums):
            vals = sorted(set(nums))
            parts = []
            i = 0
            while i < len(vals):
                j = i
                while j + 1 < len(vals) and vals[j + 1] == vals[j] + 1:
                    j += 1
                parts.append(str(vals[i]) if i == j else f'{vals[i]}-{vals[j]}')
                i = j + 1
            return ','.join(parts)
        """}),
    T("expand_ranges",
      {"expand.py": """
        def expand(spec):
            return [int(x) for x in spec.split(',')]
        """},
      """
        import pytest
        from expand import expand
        def test_expand():
            assert expand('1-3,5') == [1, 2, 3, 5]
            assert expand(' 7 , 9-10 ') == [7, 9, 10]
            assert expand('') == []
        def test_reversed():
            with pytest.raises(ValueError):
                expand('5-3')
        """,
      "Make expand(spec) in expand.py turn a comma-separated list of non-negative numbers and 'a-b' ranges into a "
      "list of integers, allowing spaces around parts. An empty string gives [], and a range whose end is below its "
      "start raises ValueError.",
      {"expand.py": """
        def expand(spec):
            out = []
            for part in spec.split(','):
                part = part.strip()
                if not part:
                    continue
                if '-' in part:
                    a, b = (int(x) for x in part.split('-', 1))
                    if b < a:
                        raise ValueError(f'reversed range: {part}')
                    out.extend(range(a, b + 1))
                else:
                    out.append(int(part))
            return out
        """}),
    T("valid_date",
      {"dates.py": """
        def is_valid_date(y, m, d):
            return 1 <= m <= 12 and 1 <= d <= 31
        """},
      """
        from dates import is_valid_date
        def test_dates():
            assert is_valid_date(2024, 2, 29)
            assert not is_valid_date(2023, 2, 29)
            assert not is_valid_date(1900, 2, 29)
            assert is_valid_date(2000, 2, 29)
            assert not is_valid_date(2023, 4, 31)
            assert not is_valid_date(2023, 13, 1)
            assert not is_valid_date(2023, 1, 0)
        """,
      "Make is_valid_date(y, m, d) in dates.py check the day against the real length of the month, with Gregorian "
      "leap years (divisible by 4, except centuries not divisible by 400). Do not import datetime or calendar.",
      {"dates.py": """
        def is_valid_date(y, m, d):
            if not 1 <= m <= 12:
                return False
            leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
            days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
            return 1 <= d <= days
        """}),
    T("truncate_words",
      {"trunc.py": """
        def truncate_words(text, n, suffix='...'):
            return text[:n]
        """},
      """
        from trunc import truncate_words
        def test_truncate():
            assert truncate_words('one two  three four', 2) == 'one two...'
            assert truncate_words('one two', 2) == 'one two'
            assert truncate_words('a b c', 1, suffix=' [more]') == 'a [more]'
            assert truncate_words('  spaced   out  ', 5) == 'spaced out'
        """,
      "Make truncate_words(text, n, suffix='...') in trunc.py keep the first n words joined by single spaces, and "
      "append suffix only when words were dropped.",
      {"trunc.py": """
        def truncate_words(text, n, suffix='...'):
            words = text.split()
            kept = ' '.join(words[:n])
            return kept + suffix if len(words) > n else kept
        """}),
    T("levenshtein",
      {"edit.py": """
        def distance(a, b):
            return abs(len(a) - len(b))
        """},
      """
        from edit import distance
        def test_distance():
            assert distance('kitten', 'sitting') == 3
            assert distance('', 'abc') == 3
            assert distance('flaw', 'lawn') == 2
            assert distance('same', 'same') == 0
        """,
      "Make distance(a, b) in edit.py return the Levenshtein edit distance (insertions, deletions, substitutions).",
      {"edit.py": """
        def distance(a, b):
            prev = list(range(len(b) + 1))
            for i, ca in enumerate(a, 1):
                cur = [i]
                for j, cb in enumerate(b, 1):
                    cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
                prev = cur
            return prev[-1]
        """}),
    T("group_by",
      {"groups.py": """
        def group_by(items, key):
            return {key(x): x for x in items}
        """},
      """
        from groups import group_by
        def test_group():
            assert group_by(['apple', 'avocado', 'banana'], lambda s: s[0]) == {'a': ['apple', 'avocado'], 'b': ['banana']}
            assert list(group_by([3, 1, 2, 4], lambda n: n % 2)) == [1, 0]
            assert group_by([], len) == {}
        """,
      "Make group_by(items, key) in groups.py return a dict from each key to the list of items with that key, keeping "
      "item order and the order keys first appear.",
      {"groups.py": """
        def group_by(items, key):
            out = {}
            for x in items:
                out.setdefault(key(x), []).append(x)
            return out
        """}),
    T("deep_merge",
      {"merge.py": """
        def deep_merge(a, b):
            return {**a, **b}
        """},
      """
        from merge import deep_merge
        def test_merge():
            a = {'x': 1, 'n': {'p': 1, 'q': {'r': 1}}}
            b = {'y': 2, 'n': {'q': {'s': 2}, 'p': 3}}
            assert deep_merge(a, b) == {'x': 1, 'y': 2, 'n': {'p': 3, 'q': {'r': 1, 's': 2}}}
            assert a == {'x': 1, 'n': {'p': 1, 'q': {'r': 1}}}
            assert deep_merge({'k': {'a': 1}}, {'k': 5}) == {'k': 5}
        """,
      "Make deep_merge(a, b) in merge.py merge nested dicts recursively with b's values winning; a non-dict value in b "
      "replaces whatever a had. Neither input may be modified.",
      {"merge.py": """
        import copy

        def deep_merge(a, b):
            out = copy.deepcopy(a)
            for k, v in b.items():
                if isinstance(v, dict) and isinstance(out.get(k), dict):
                    out[k] = deep_merge(out[k], v)
                else:
                    out[k] = copy.deepcopy(v)
            return out
        """}),
    T("ordinal",
      {"ordinals.py": """
        def ordinal(n):
            return f'{n}th'
        """},
      """
        from ordinals import ordinal
        def test_ordinal():
            assert [ordinal(i) for i in (1, 2, 3, 4)] == ['1st', '2nd', '3rd', '4th']
            assert [ordinal(i) for i in (11, 12, 13)] == ['11th', '12th', '13th']
            assert [ordinal(i) for i in (21, 22, 101, 111, 112)] == ['21st', '22nd', '101st', '111th', '112th']
            assert ordinal(0) == '0th'
        """,
      "Make ordinal(n) in ordinals.py add the English suffix: st, nd, rd for numbers ending in 1, 2, 3, except "
      "those ending in 11, 12, 13, which take th like everything else.",
      {"ordinals.py": """
        def ordinal(n):
            if n % 100 in (11, 12, 13):
                return f'{n}th'
            return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"
        """}),
    T("to_24h",
      {"clock.py": """
        def to_24h(t):
            return t.replace(' am', '').replace(' pm', '')
        """},
      """
        from clock import to_24h
        def test_clock():
            assert to_24h('2:05 pm') == '14:05'
            assert to_24h('12:00 am') == '00:00'
            assert to_24h('12:30 PM') == '12:30'
            assert to_24h('9:15 AM') == '09:15'
        """,
      "Make to_24h(t) in clock.py convert 'h:mm am' or 'h:mm pm' (either case) to zero-padded 24-hour 'HH:MM'; "
      "12 am is 00 and 12 pm is 12.",
      {"clock.py": """
        def to_24h(t):
            clock, half = t.split()
            h, m = clock.split(':')
            h = int(h) % 12 + (12 if half.lower() == 'pm' else 0)
            return f'{h:02d}:{m}'
        """}),
    T("account",
      {"bank.py": """
        class Account:
            def __init__(self, balance=0):
                self.balance = balance

            def deposit(self, amount):
                self.balance += amount

            def withdraw(self, amount):
                self.balance -= amount
        """},
      """
        import pytest
        from bank import Account
        def test_flow():
            a = Account(10)
            a.deposit(5)
            a.withdraw(12)
            assert a.balance == 3
        def test_rules():
            a = Account(10)
            for bad in (0, -1):
                with pytest.raises(ValueError):
                    a.deposit(bad)
                with pytest.raises(ValueError):
                    a.withdraw(bad)
            with pytest.raises(ValueError):
                a.withdraw(11)
            assert a.balance == 10
        """,
      "In bank.py, make deposit and withdraw raise ValueError for an amount that is not positive, and make withdraw "
      "raise ValueError instead of going below zero. A refused call leaves the balance unchanged.",
      {"bank.py": """
        class Account:
            def __init__(self, balance=0):
                self.balance = balance

            def deposit(self, amount):
                if amount <= 0:
                    raise ValueError('amount must be positive')
                self.balance += amount

            def withdraw(self, amount):
                if amount <= 0:
                    raise ValueError('amount must be positive')
                if amount > self.balance:
                    raise ValueError('insufficient funds')
                self.balance -= amount
        """}),
    T("determinant",
      {"det.py": """
        def det(m):
            return m[0][0] * m[1][1] - m[0][1] * m[1][0]
        """},
      """
        import pytest
        from det import det
        def test_det():
            assert det([[4]]) == 4
            assert det([[1, 2], [3, 4]]) == -2
            assert det([[2, 0, 1], [1, 3, 2], [1, 1, 1]]) == 0
            assert det([[1, 2, 3, 4], [5, 6, 7, 8], [2, 6, 4, 8], [3, 1, 1, 2]]) == 72
        def test_square():
            with pytest.raises(ValueError):
                det([[1, 2, 3], [4, 5, 6]])
        """,
      "Make det(m) in det.py return the determinant of a square matrix of any size (lists of rows of integers), and "
      "raise ValueError when the matrix is not square.",
      {"det.py": """
        def det(m):
            n = len(m)
            if any(len(row) != n for row in m):
                raise ValueError('matrix must be square')
            if n == 1:
                return m[0][0]
            return sum(
                (-1) ** j * m[0][j] * det([row[:j] + row[j + 1:] for row in m[1:]])
                for j in range(n)
            )
        """}),
    T("two_stack_queue",
      {"fifo.py": """
        class Queue:
            def __init__(self):
                self._items = []

            def enqueue(self, x):
                self._items.append(x)

            def dequeue(self):
                return self._items.pop()

            def __len__(self):
                return len(self._items)
        """},
      """
        import pytest
        from fifo import Queue
        def test_fifo():
            q = Queue()
            for x in (1, 2, 3):
                q.enqueue(x)
            assert q.dequeue() == 1
            q.enqueue(4)
            assert [q.dequeue() for _ in range(3)] == [2, 3, 4]
            assert len(q) == 0
        def test_peek_and_empty():
            q = Queue()
            q.enqueue('a')
            assert q.peek() == 'a' and len(q) == 1
            q.dequeue()
            with pytest.raises(IndexError):
                q.dequeue()
            with pytest.raises(IndexError):
                q.peek()
        """,
      "Make Queue in fifo.py first-in first-out, add peek() returning the next item without removing it, and make "
      "dequeue and peek raise IndexError when the queue is empty.",
      {"fifo.py": """
        from collections import deque

        class Queue:
            def __init__(self):
                self._items = deque()

            def enqueue(self, x):
                self._items.append(x)

            def dequeue(self):
                if not self._items:
                    raise IndexError('dequeue from empty queue')
                return self._items.popleft()

            def peek(self):
                if not self._items:
                    raise IndexError('peek at empty queue')
                return self._items[0]

            def __len__(self):
                return len(self._items)
        """}),
    T("unique_paths",
      {"grid.py": """
        from math import comb

        def unique_paths(grid):
            rows, cols = len(grid), len(grid[0])
            return comb(rows + cols - 2, rows - 1)
        """},
      """
        from grid import unique_paths
        def test_paths():
            assert unique_paths([[0, 0, 0], [0, 0, 0]]) == 3
            assert unique_paths([[0, 0, 0], [0, 1, 0], [0, 0, 0]]) == 2
            assert unique_paths([[1, 0], [0, 0]]) == 0
            assert unique_paths([[0, 1], [1, 0]]) == 0
            assert unique_paths([[0]]) == 1
        """,
      "Make unique_paths(grid) in grid.py count paths from the top-left to the bottom-right cell moving only right "
      "or down, where a cell holding 1 is blocked (a blocked start or end means 0 paths).",
      {"grid.py": """
        def unique_paths(grid):
            cols = len(grid[0])
            ways = [0] * cols
            ways[0] = 1
            for row in grid:
                for j, cell in enumerate(row):
                    if cell:
                        ways[j] = 0
                    elif j:
                        ways[j] += ways[j - 1]
            return ways[-1]
        """}),
    T("hex_to_rgb",
      {"color.py": """
        def hex_to_rgb(s):
            return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
        """},
      """
        import pytest
        from color import hex_to_rgb
        def test_hex():
            assert hex_to_rgb('#ff8800') == (255, 136, 0)
            assert hex_to_rgb('#F80') == (255, 136, 0)
            assert hex_to_rgb('#000000') == (0, 0, 0)
        def test_bad():
            for bad in ('ff8800', '#ff88', '#gg0000', ''):
                with pytest.raises(ValueError):
                    hex_to_rgb(bad)
        """,
      "Make hex_to_rgb(s) in color.py accept '#rrggbb' or the short '#rgb' form in either case, and raise ValueError "
      "for anything else (missing '#', wrong length, non-hex digits).",
      {"color.py": """
        import re

        def hex_to_rgb(s):
            if not re.fullmatch(r'#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})', s):
                raise ValueError(f'bad colour: {s!r}')
            h = s[1:]
            if len(h) == 3:
                h = ''.join(c * 2 for c in h)
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        """}),
    T("rgb_to_hex",
      {"tohex.py": """
        def rgb_to_hex(r, g, b):
            return f'#{r}{g}{b}'
        """},
      """
        import pytest
        from tohex import rgb_to_hex
        def test_hex():
            assert rgb_to_hex(255, 136, 0) == '#ff8800'
            assert rgb_to_hex(0, 0, 0) == '#000000'
            assert rgb_to_hex(1, 2, 3) == '#010203'
        def test_range():
            for bad in ((256, 0, 0), (0, -1, 0)):
                with pytest.raises(ValueError):
                    rgb_to_hex(*bad)
        """,
      "Make rgb_to_hex(r, g, b) in tohex.py return '#rrggbb' in lowercase with two digits per channel, raising "
      "ValueError for a channel outside 0..255.",
      {"tohex.py": """
        def rgb_to_hex(r, g, b):
            for c in (r, g, b):
                if not 0 <= c <= 255:
                    raise ValueError(f'channel out of range: {c}')
            return f'#{r:02x}{g:02x}{b:02x}'
        """}),
    T("nested_get",
      {"lookup.py": """
        def nested_get(data, path, default=None):
            return data.get(path, default)
        """},
      """
        from lookup import nested_get
        def test_get():
            data = {'a': {'b': [{'c': 1}, {'c': 2}]}, 'x': None}
            assert nested_get(data, 'a.b.1.c') == 2
            assert nested_get(data, 'a.b.0') == {'c': 1}
            assert nested_get(data, 'a.z', 'none') == 'none'
            assert nested_get(data, 'a.b.5.c', 0) == 0
            assert nested_get(data, 'x') is None
            assert nested_get(data, 'x.y', 'd') == 'd'
        """,
      "Make nested_get(data, path, default=None) in lookup.py follow a dotted path through dicts (by key) and lists "
      "(by integer index), returning default as soon as a step does not exist.",
      {"lookup.py": """
        def nested_get(data, path, default=None):
            cur = data
            for part in path.split('.'):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
                    cur = cur[int(part)]
                else:
                    return default
            return cur
        """}),
    T("pluralize",
      {"plural.py": """
        def pluralize(word, count):
            return f'{count} {word}s'
        """},
      """
        from plural import pluralize
        def test_plural():
            assert pluralize('apple', 1) == '1 apple'
            assert pluralize('apple', 2) == '2 apples'
            assert pluralize('apple', 0) == '0 apples'
            assert pluralize('city', 3) == '3 cities'
            assert pluralize('day', 2) == '2 days'
            assert [pluralize(w, 2) for w in ('box', 'bus', 'buzz', 'church', 'dish')] == \\
                ['2 boxes', '2 buses', '2 buzzes', '2 churches', '2 dishes']
        """,
      "Make pluralize(word, count) in plural.py return '<count> <word>', using the plural unless count is 1. "
      "Plural rules: a y after a consonant becomes ies; words ending in s, x, z, ch or sh add es; others add s.",
      {"plural.py": """
        def pluralize(word, count):
            if count == 1:
                return f'{count} {word}'
            if word.endswith('y') and len(word) > 1 and word[-2] not in 'aeiou':
                plural = word[:-1] + 'ies'
            elif word.endswith(('s', 'x', 'z', 'ch', 'sh')):
                plural = word + 'es'
            else:
                plural = word + 's'
            return f'{count} {plural}'
        """}),
    T("sort_versions",
      {"versions.py": """
        def sort_versions(versions):
            return sorted(versions)
        """},
      """
        from versions import sort_versions
        def test_sort():
            assert sort_versions(['1.10', '1.2', '1.2.1', '0.9']) == ['0.9', '1.2', '1.2.1', '1.10']
            assert sort_versions(['2.0', '2', '2.0.0']) == ['2', '2.0', '2.0.0']
        """,
      "Make sort_versions(versions) in versions.py sort dotted version strings by their numeric parts, so 1.10 comes "
      "after 1.2; when one is a prefix of another (2 and 2.0), the shorter comes first.",
      {"versions.py": """
        def sort_versions(versions):
            return sorted(versions, key=lambda v: [int(p) for p in v.split('.')])
        """}),
    T("interval_intersect",
      {"spans.py": """
        def intersect(a, b):
            return a
        """},
      """
        from spans import intersect
        def test_intersect():
            a = [(0, 2), (5, 10), (13, 23), (24, 25)]
            b = [(1, 5), (8, 12), (15, 24), (25, 26)]
            assert intersect(a, b) == [(1, 2), (5, 5), (8, 10), (15, 23), (24, 24), (25, 25)]
            assert intersect([(1, 3)], []) == []
            assert intersect([(1, 3)], [(4, 6)]) == []
        """,
      "Make intersect(a, b) in spans.py return the intersections of two lists of sorted, disjoint closed intervals "
      "(start, end) as a sorted list; intervals that touch at one point intersect in a single-point interval.",
      {"spans.py": """
        def intersect(a, b):
            i = j = 0
            out = []
            while i < len(a) and j < len(b):
                lo = max(a[i][0], b[j][0])
                hi = min(a[i][1], b[j][1])
                if lo <= hi:
                    out.append((lo, hi))
                if a[i][1] < b[j][1]:
                    i += 1
                else:
                    j += 1
            return out
        """}),
    T("simplify_fraction",
      {"fraction.py": """
        def simplify(n, d):
            return (n, d)
        """},
      """
        import pytest
        from fraction import simplify
        def test_simplify():
            assert simplify(6, 8) == (3, 4)
            assert simplify(-6, 8) == (-3, 4)
            assert simplify(6, -8) == (-3, 4)
            assert simplify(-6, -8) == (3, 4)
            assert simplify(0, 5) == (0, 1)
        def test_zero():
            with pytest.raises(ValueError):
                simplify(1, 0)
        """,
      "Make simplify(n, d) in fraction.py reduce the fraction to lowest terms with a positive denominator (the sign "
      "goes on the numerator), give (0, 1) for zero, and raise ValueError when d is 0.",
      {"fraction.py": """
        from math import gcd

        def simplify(n, d):
            if d == 0:
                raise ValueError('zero denominator')
            if d < 0:
                n, d = -n, -d
            g = gcd(n, d)
            return (n // g, d // g)
        """}),
    T("max_subarray",
      {"kadane.py": """
        def max_subarray(nums):
            return sum(nums)
        """},
      """
        import pytest
        from kadane import max_subarray
        def test_max():
            assert max_subarray([-2, 1, -3, 4, -1, 2, 1, -5, 4]) == 6
            assert max_subarray([-3, -1, -2]) == -1
            assert max_subarray([5]) == 5
        def test_empty():
            with pytest.raises(ValueError):
                max_subarray([])
        """,
      "Make max_subarray(nums) in kadane.py return the largest sum of a non-empty contiguous run (for all-negative "
      "input that is the largest element), and raise ValueError for an empty list.",
      {"kadane.py": """
        def max_subarray(nums):
            if not nums:
                raise ValueError('empty input')
            best = cur = nums[0]
            for x in nums[1:]:
                cur = max(x, cur + x)
                best = max(best, cur)
            return best
        """}),
    T("find_duplicates",
      {"dupes.py": """
        def find_duplicates(items):
            return list(set(items))
        """},
      """
        from dupes import find_duplicates
        def test_dupes():
            assert find_duplicates([3, 1, 3, 2, 1, 3]) == [1, 3]
            assert find_duplicates(['b', 'a', 'b']) == ['b']
            assert find_duplicates([1, 2, 3]) == []
        """,
      "Make find_duplicates(items) in dupes.py return, sorted, each item that appears more than once (listed once).",
      {"dupes.py": """
        from collections import Counter

        def find_duplicates(items):
            return sorted(x for x, n in Counter(items).items() if n > 1)
        """}),
    T("config_constant",
      {"config.py": """
        MAX_RETRIES = 5
        """,
       "client.py": """
        def retry_limit():
            return 3
        """},
      """
        import config
        import client
        def test_limit(monkeypatch):
            assert client.retry_limit() == 5
            monkeypatch.setattr(config, 'MAX_RETRIES', 7)
            assert client.retry_limit() == 7
        """,
      "Make retry_limit() in client.py return config.MAX_RETRIES from config.py, read at call time (import the "
      "config module, not the name) so a changed setting is seen.",
      {"client.py": """
        import config

        def retry_limit():
            return config.MAX_RETRIES
        """}),
    T("sanitize_filename",
      {"files.py": """
        def sanitize(name):
            return name.replace('/', '_')
        """},
      """
        from files import sanitize
        def test_sanitize():
            assert sanitize('a/b\\\\c:d*e?f"g<h>i|j') == 'a_b_c_d_e_f_g_h_i_j'
            assert sanitize('  .report.  ') == 'report'
            assert sanitize('...') == 'untitled'
            assert sanitize('') == 'untitled'
            assert len(sanitize('x' * 300)) == 255
        """,
      'Make sanitize(name) in files.py replace each of the characters / \\\\ : * ? " < > | with an underscore, strip '
      "leading and trailing spaces and dots, return 'untitled' if nothing is left, and cut the result to 255 characters.",
      {"files.py": """
        import re

        def sanitize(name):
            cleaned = re.sub(r'[/\\\\:*?"<>|]', '_', name).strip(' .')
            return (cleaned or 'untitled')[:255]
        """}),
    T("count_islands",
      {"islands.py": """
        def count_islands(grid):
            return sum(row.count('1') for row in grid)
        """},
      """
        from islands import count_islands
        def test_islands():
            grid = ['11000', '11000', '00100', '00011']
            assert count_islands(grid) == 3
            assert count_islands(['101', '010', '101']) == 5
            assert count_islands(['111', '101', '111']) == 1
            assert count_islands([]) == 0
        """,
      "Make count_islands(grid) in islands.py count groups of '1' cells connected up, down, left or right (not "
      "diagonally). The grid is a list of equal-length strings of '0' and '1'.",
      {"islands.py": """
        def count_islands(grid):
            seen = set()
            count = 0
            for r, row in enumerate(grid):
                for c, cell in enumerate(row):
                    if cell != '1' or (r, c) in seen:
                        continue
                    count += 1
                    stack = [(r, c)]
                    seen.add((r, c))
                    while stack:
                        y, x = stack.pop()
                        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                            if 0 <= ny < len(grid) and 0 <= nx < len(row) and grid[ny][nx] == '1' and (ny, nx) not in seen:
                                seen.add((ny, nx))
                                stack.append((ny, nx))
            return count
        """}),
    T("binary_search",
      {"search.py": """
        from bisect import bisect_left

        def find(sorted_items, target):
            return bisect_left(sorted_items, target)
        """},
      """
        from search import find
        def test_find():
            assert find([1, 3, 5, 7], 5) == 2
            assert find([1, 3, 5, 7], 4) == -1
            assert find([1, 3, 5, 7], 9) == -1
            assert find([2, 2, 2, 3], 2) == 0
            assert find([], 1) == -1
        """,
      "Make find(sorted_items, target) in search.py return the index of the first occurrence of target in the sorted "
      "list, or -1 when it is absent.",
      {"search.py": """
        from bisect import bisect_left

        def find(sorted_items, target):
            i = bisect_left(sorted_items, target)
            return i if i < len(sorted_items) and sorted_items[i] == target else -1
        """}),
    T("mode",
      {"modes.py": """
        from collections import Counter

        def mode(values):
            return Counter(values).most_common(1)[0][0]
        """},
      """
        import pytest
        from modes import mode
        def test_mode():
            assert mode([1, 2, 2, 3]) == 2
            assert mode([3, 3, 1, 1, 2]) == 1
            assert mode([5, 4, 4, 5]) == 4
        def test_empty():
            with pytest.raises(ValueError):
                mode([])
        """,
      "Make mode(values) in modes.py return the most common value, choosing the smallest value on a tie, and raise "
      "ValueError for an empty list.",
      {"modes.py": """
        from collections import Counter

        def mode(values):
            if not values:
                raise ValueError('empty input')
            counts = Counter(values)
            top = max(counts.values())
            return min(v for v, n in counts.items() if n == top)
        """}),
    T("parse_size",
      {"sizes.py": """
        def parse_size(s):
            return int(s)
        """},
      """
        import pytest
        from sizes import parse_size
        def test_sizes():
            assert parse_size('512') == 512
            assert parse_size('1.5 KB') == 1536
            assert parse_size('2mb') == 2 * 1024 ** 2
            assert parse_size('1 GB') == 1024 ** 3
            assert parse_size('10 B') == 10
        def test_bad():
            for bad in ('', 'KB', '1 TB', 'x5'):
                with pytest.raises(ValueError):
                    parse_size(bad)
        """,
      "Make parse_size(s) in sizes.py turn a number with an optional unit B, KB, MB or GB (1024-based, any case, "
      "optional space, decimals allowed) into a whole number of bytes, and raise ValueError for anything else.",
      {"sizes.py": """
        import re

        UNITS = {'': 1, 'b': 1, 'kb': 1024, 'mb': 1024 ** 2, 'gb': 1024 ** 3}

        def parse_size(s):
            m = re.fullmatch(r'\\s*(\\d+(?:\\.\\d+)?)\\s*([a-zA-Z]*)\\s*', s)
            if not m or m.group(2).lower() not in UNITS:
                raise ValueError(f'bad size: {s!r}')
            return int(float(m.group(1)) * UNITS[m.group(2).lower()])
        """}),
    T("wildcard_match",
      {"wildcard.py": """
        def matches(pattern, text):
            return pattern == text
        """},
      """
        from wildcard import matches
        def test_match():
            assert matches('a?c', 'abc')
            assert matches('*.py', 'main.py')
            assert not matches('*.py', 'main.pyc')
            assert matches('a*b*c', 'aXXbYYc')
            assert matches('*', '')
            assert not matches('?', '')
            assert matches('ab', 'ab') and not matches('ab', 'abc')
        """,
      "Make matches(pattern, text) in wildcard.py do a full match where ? stands for exactly one character and * for "
      "any run of characters, including none. No other character is special.",
      {"wildcard.py": """
        def matches(pattern, text):
            p = t = 0
            star = mark = -1
            while t < len(text):
                if p < len(pattern) and pattern[p] in ('?', text[t]):
                    p += 1
                    t += 1
                elif p < len(pattern) and pattern[p] == '*':
                    star, mark = p, t
                    p += 1
                elif star != -1:
                    p = star + 1
                    mark += 1
                    t = mark
                else:
                    return False
            while p < len(pattern) and pattern[p] == '*':
                p += 1
            return p == len(pattern)
        """}),
    T("eval_rpn",
      {"rpn.py": """
        def eval_rpn(expr):
            raise NotImplementedError
        """},
      """
        import pytest
        from rpn import eval_rpn
        def test_rpn():
            assert eval_rpn('3 4 + 2 *') == 14
            assert eval_rpn('5 1 2 + 4 * + 3 -') == 14
            assert eval_rpn('7 2 /') == 3.5
            assert eval_rpn('2 -3 *') == -6
        def test_bad():
            for bad in ('', '1 +', '1 2', '1 2 ^'):
                with pytest.raises(ValueError):
                    eval_rpn(bad)
        """,
      "Implement eval_rpn(expr) in rpn.py: evaluate a space-separated reverse Polish expression of numbers (possibly "
      "negative) and + - * / (true division). Raise ValueError for an empty or malformed expression, including an "
      "unknown operator or leftover numbers.",
      {"rpn.py": """
        import operator

        OPS = {'+': operator.add, '-': operator.sub, '*': operator.mul, '/': operator.truediv}

        def eval_rpn(expr):
            stack = []
            for tok in expr.split():
                if tok in OPS:
                    if len(stack) < 2:
                        raise ValueError('not enough operands')
                    b, a = stack.pop(), stack.pop()
                    stack.append(OPS[tok](a, b))
                else:
                    try:
                        stack.append(float(tok) if '.' in tok else int(tok))
                    except ValueError:
                        raise ValueError(f'bad token: {tok}') from None
            if len(stack) != 1:
                raise ValueError('malformed expression')
            return stack[0]
        """}),
    T("multiset_diff",
      {"diff.py": """
        def diff(old, new):
            return sorted(set(new) - set(old)), sorted(set(old) - set(new))
        """},
      """
        from diff import diff
        def test_diff():
            assert diff([1, 2, 2, 3], [2, 3, 3, 4]) == ([3, 4], [1, 2])
            assert diff(['a'], ['a']) == ([], [])
            assert diff([], [5, 5]) == ([5, 5], [])
        """,
      "Make diff(old, new) in diff.py return (added, removed) as sorted lists, counting repeats: an item present twice "
      "in new and once in old is added once.",
      {"diff.py": """
        from collections import Counter

        def diff(old, new):
            o, n = Counter(old), Counter(new)
            return sorted((n - o).elements()), sorted((o - n).elements())
        """}),
]
