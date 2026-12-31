"""Credential detection, redaction, and story-aware screening (INV-004, D-061).

Combines Mycelium's fail-closed intake rules with BoneAmanita's secrets.py upgrades:
- Luhn-verified credit cards and SSNs.
- 32+ char mixed hex and 24+ char high-entropy token blobs (with path/snake_case exclusions).
- Sensitive JSON key-name screening (with _KEY_ABOUT allowlist for metadata keys).
- ``in_story=True`` mode so in-fiction adventure passwords ("the password is oak") work
  while real API keys, PEM keys, cards, SSNs, and high-entropy secrets stay blocked.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

# CerebrospinalFluidFilter: invisible characters, and Cyrillic and Greek letters that pass for Latin ones.
_INVISIBLE_RE = re.compile(r"[\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF]")
_HOMOGLYPHS = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y", "\u0445": "x",
    "\u0410": "A", "\u0415": "E", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0425": "X",
    "\u03b1": "a", "\u03bf": "o", "\u03c1": "p", "\u03ba": "k", "\u03bd": "v",
})

# What the programs without error codes answer in place of a reply. Their pages put the message back in the box.
WITHHELD = (
    "[System] That looks like a password or a key. It was not sent to the model, and it was not saved. "
    "Take it out, then send the rest."
)

_CREDENTIAL_SHAPE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}"
    r"|hf_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35})\b"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\b"
    r"|\bBearer[ \t]+[A-Za-z0-9._~+/-]{16,}"
    r"|(?<![A-Za-z0-9-])\d{3}-\d{2}-\d{4}(?![A-Za-z0-9-])",
    re.IGNORECASE,
)

_CARD_CANDIDATE = re.compile(r"(?<![A-Za-z0-9-])([2-6](?:[ -]?\d){12,18})(?![A-Za-z0-9-])")
_HEX_SECRET = re.compile(r"(?<![A-Fa-f0-9])([A-Fa-f0-9]{32,})(?![A-Fa-f0-9])")
_BLOB_CANDIDATE = re.compile(r"(?<![A-Za-z0-9_/+=-])([A-Za-z0-9_/+=-]{24,})(?![A-Za-z0-9_/+=-])")

_NAMED_CREDENTIAL = re.compile(
    r"(?<![^\W_])(?:password|passwd|passphrase|passcode|pin(?:[ _-](?:code|number))?|api[ _-]?key|client[ _-]?secret"
    r"|secret[ _-]?key|(?:access|auth|refresh)[ _-]?token)\b"
    r"""["']?[ \t]*(?:(?P<assignment>[:=])|[ \t]+(?:is|was)\b)\s*"""
    r"""(?P<quote>["'])?(?P<value>[^\s"',;]+)""",
    re.IGNORECASE,
)

_DESCRIPTIVE_WORDS = {
    "a", "an", "at", "being", "changed", "correct", "different", "expired", "for", "from",
    "important", "in", "invalid", "long", "missing", "my", "none", "not", "on", "our", "required",
    "reset", "safe", "saved", "short", "somewhere", "stored", "strong", "the", "under", "valid",
    "very", "weak", "with", "written", "wrong", "your",
}

_SENSITIVE_KEY_RE = re.compile(
    r"(?:password|passwd|passphrase|passcode|api_?key|secret|access_?token|auth_?token|"
    r"refresh_?token|private_?key|cvv|cvc|ssn|iban|bank_?account|routing_?number|otp)\b",
    re.I,
)
_KEY_ABOUT_ALLOWLIST = re.compile(
    r"(?:hint|manager|policy|length|strength|changed|reset|required|prompt|label|status|rule)$",
    re.I,
)


def clean_invisible_and_homoglyphs(text: str) -> str:
    """A copy for checks to read, with invisible characters gone and look-alike letters made Latin.

    Never send or store it: it garbles any text really written in Cyrillic or Greek.
    """
    if not text:
        return text
    return unicodedata.normalize("NFKC", _INVISIBLE_RE.sub("", text)).translate(_HOMOGLYPHS)


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _shannon_entropy(token: str) -> float:
    if not token:
        return 0.0
    counts = Counter(token)
    length = len(token)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_high_entropy_blob(token: str) -> bool:
    if "/" in token or "_" in token or "-" in token and token.count("-") >= 3:
        return False
    has_digit = any(c.isdigit() for c in token)
    upper = sum(1 for c in token if c.isupper())
    lower = sum(1 for c in token if c.islower())
    if not has_digit or upper < max(2, int(len(token) * 0.15)) or lower < max(2, int(len(token) * 0.15)):
        return False
    return _shannon_entropy(token) >= 3.5


def _is_mixed_hex_secret(token: str) -> bool:
    has_digit = any(c.isdigit() for c in token)
    has_alpha = any(c.isalpha() for c in token)
    return has_digit and has_alpha and _shannon_entropy(token) >= 3.0


def credential_key(key: str) -> bool:
    """Return True if a mapping key name looks like a raw credential field (not metadata)."""
    clean = key.strip()
    if not clean or _KEY_ABOUT_ALLOWLIST.search(clean):
        return False
    return bool(_SENSITIVE_KEY_RE.search(clean))


def has_credential(text: str, *, in_story: bool = False, in_code: bool = False) -> bool:
    """Detect credentials in text. Pass ``in_story=True`` in fiction to allow puzzle passwords.

    ``in_code=True`` keeps to known key formats and cards. Talk about code is full of commit hashes, long names with
    digits and lines like ``password = ask()``, and refusing those would make Spore useless.
    """
    if not text:
        return False
    # Read as written and undisguised, so callers can pass on the text they were given.
    plain = clean_invisible_and_homoglyphs(text)
    return _finds_credential(text, in_story, in_code) or (plain != text and _finds_credential(plain, in_story, in_code))


def _finds_credential(text: str, in_story: bool, in_code: bool = False) -> bool:
    if _CREDENTIAL_SHAPE.search(text):
        return True
    for match in _CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"[ -]", "", match.group(1))
        if _luhn_valid(digits):
            return True
    if in_code:
        return False
    for match in _HEX_SECRET.finditer(text):
        if _is_mixed_hex_secret(match.group(1)):
            return True
    for match in _BLOB_CANDIDATE.finditer(text):
        if _is_high_entropy_blob(match.group(1)):
            return True
    if not in_story:
        return any(
            match["assignment"] or match["quote"]
            or match["value"].casefold().rstrip(".!?") not in _DESCRIPTIVE_WORDS
            for match in _NAMED_CREDENTIAL.finditer(text)
        )
    return False


def redact(text: str, *, in_story: bool = False) -> str:
    """Redact detected credentials in-place with ``[withheld: credential]`` for safe logs/exports."""
    if not text:
        return text
    out = _CREDENTIAL_SHAPE.sub("[withheld: credential]", text)
    out = _CARD_CANDIDATE.sub(
        lambda m: "[withheld: card]" if _luhn_valid(re.sub(r"[ -]", "", m.group(1))) else m.group(0),
        out,
    )
    out = _HEX_SECRET.sub(
        lambda m: "[withheld: secret]" if _is_mixed_hex_secret(m.group(1)) else m.group(0),
        out,
    )
    out = _BLOB_CANDIDATE.sub(
        lambda m: "[withheld: token]" if _is_high_entropy_blob(m.group(1)) else m.group(0),
        out,
    )
    if not in_story:
        def _scrub_named(m: re.Match[str]) -> str:
            if m["assignment"] or m["quote"] or m["value"].casefold().rstrip(".!?") not in _DESCRIPTIVE_WORDS:
                return "[withheld: credential]"
            return m.group(0)

        out = _NAMED_CREDENTIAL.sub(_scrub_named, out)
    return out


def scrub_all(data: Any, *, in_story: bool = False) -> Any:
    """Recursively scrub credentials across nested dicts, lists, and strings."""
    if isinstance(data, str):
        return redact(data, in_story=in_story)
    if isinstance(data, list):
        return [scrub_all(item, in_story=in_story) for item in data]
    if isinstance(data, tuple):
        return tuple(scrub_all(item, in_story=in_story) for item in data)
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            if not in_story and isinstance(k, str) and credential_key(k) and isinstance(v, str) and v.strip():
                cleaned[k] = "[withheld: credential]"
            else:
                cleaned[k] = scrub_all(v, in_story=in_story)
        return cleaned
    return data
