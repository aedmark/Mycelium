import re


_CREDENTIAL_SHAPE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}"
    r"|hf_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35})\b"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\b"
    r"|\bBearer[ \t]+[A-Za-z0-9._~+/-]{16,}",
    re.IGNORECASE,
)
_NAMED_CREDENTIAL = re.compile(
    r"(?<![^\W_])(?:password|passwd|passphrase|passcode|pin(?:[ _-](?:code|number))?|api[ _-]?key|client[ _-]?secret"
    r"|secret[ _-]?key|(?:access|auth|refresh)[ _-]?token)\b"
    r"""["']?[ \t]*(?:(?P<assignment>[:=])|[ \t]+(?:is|was)\b)\s*"""
    r"""(?P<quote>["'])?(?P<value>[^\s"',;]+)""",
    re.IGNORECASE,
)
_DESCRIPTIVE_WORDS = {
    "a", "an", "at", "changed", "correct", "different", "expired", "for", "from",
    "important", "in", "invalid", "long", "missing", "my", "not", "on", "our", "required",
    "reset", "safe", "short", "stored", "strong", "the", "under", "valid",
    "very", "weak", "with", "wrong", "your",
}


def has_credential(text: str) -> bool:
    if _CREDENTIAL_SHAPE.search(text):
        return True
    return any(
        match["assignment"] or match["quote"]
        or match["value"].casefold().rstrip(".!?") not in _DESCRIPTIVE_WORDS
        for match in _NAMED_CREDENTIAL.finditer(text)
    )
