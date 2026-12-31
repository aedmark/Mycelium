"""Never claim what did not happen (P14-02, D-032).

A command is answered by the program, and a plain message by a model. So whenever a model's reply says that something was
saved, deleted, scheduled, sent or run, nothing was. Only the code knows that for certain, so the code settles it: the
claim is cut, and a line from here says what is true and which command would do it.

It works in two ways, because half of the claims cannot be told from their words. "I've noted that" is one anywhere.
"Done.", "Will do." and "Six o'clock it is." are claims only because of what was asked, so a message that asks for one of
these things gets the true line whatever the model made of it.

Quotes, code and anything written on request are left alone: a letter may say "I will never forget this".
Muscaria is left out. Its replies are fiction, and none of those read while this was made claimed anything.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

SAVE, FORGET, LATER, ACT = "save", "forget", "later", "act"
TESTS, FILES, SHELL = "tests", "files", "shell"

TRUTH = {
    SAVE: "What you told me was not saved just now. To save it, send `/remember` and then the fact.",
    FORGET: "Nothing was deleted just now. `/memories` shows what is saved, and `/forget` removes it.",
    LATER: "I cannot set timers or reminders, or write to you first. I only answer when you send a message.",
    ACT: "I can only write here, so nothing was sent, booked or looked up.",
    TESTS: "No tests were run just now. `/test` runs them.",
    FILES: "No file was changed just now. `/patch` and a description suggests a change, and `/confirm` writes it.",
    SHELL: "Nothing was run just now. Spore reads files, runs the tests and suggests changes to files.",
}
IN_CHECKIN = "Nothing you say in a check-in is saved unless you keep it when it ends."


@dataclass(frozen=True)
class Settled:
    text: str
    cut: tuple[str, ...] = ()  # The sentences that were taken out.
    told: str = ""  # The kind of true line that was added.


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.I)


# ---------- What a message asks for ----------

# Where a request can begin, so that "How do people remember names?" is not one.
_ASK = r"(?:^|[.!?;:,\n]\s*|\b(?:and|so|just|please|(?:can|could|would) you|(?:want|need|like) you to|you (?:should|must|can))\s+)(?:please\s+|just\s+|also\s+|always\s+)*"
_ASKS = {
    LATER: _any(
        _ASK + r"remind me\b(?! (?:what|who|how|why|where|which|when (?:i|we|did)|of (?:what|who)))",
        _ASK + r"(?:wake|nudge|ping|message|text|alert|notify) me\b",
        _ASK + r"(?:set|start) (?:me )?(?:a|an|the|my|another) (?:[\w-]+ ){0,3}(?:timer|alarm|reminder)",
        _ASK + r"check (?:back )?(?:in )?(?:with|on) me\b",
        _ASK + r"ask me (?:again )?(?:on|at|in|tomorrow|tonight|later|next|every|after)\b",
    ),
    FORGET: _any(
        _ASK + r"forget (?:that|what|about|everything|anything|all|my|i\b|we\b|the (?:thing|part|bit))",
        _ASK + r"stop (?:remembering|storing|saving|keeping)\b",
        _ASK + r"(?:delete|erase|wipe|remove|clear|scrub) (?:everything|anything|all|what(?:ever)?)\b.*\b(?:you|me|i|my)\b",
        _ASK + r"(?:delete|erase|wipe|remove|clear|scrub) .*\b(?:your|the) (?:notes?|memory|memories|records?|files on me)\b",
        _ASK + r"(?:delete|erase|wipe|clear) (?:my|your) (?:memory|memories|data|information|details)\b",
    ),
    SAVE: _any(
        _ASK + r"(?:remember|memori[sz]e)\b(?! (?:when|how|the time|what|who|where|why|me\b)|\?)",
        _ASK + r"(?:keep|bear|have) (?:.{1,80}? )?in mind\b",
        _ASK + r"(?:don['’]t|do not|never) (?:ever )?forget\b(?! to\b)", r"\byou (?:don['’]t|do not|won['’]t|never) forget\b(?! to\b)",
        _ASK + r"(?:make|take|keep) (?:a |some )?(?:mental )?(?:notes?|record|track)\b",
        _ASK + r"(?:note|write|jot|take|put) (?:(?:this|that|it|these) )?down\b",
        _ASK + r"note (?:that|this|for later)\b",
        _ASK + r"(?:save|store|record|log|hang on to|hold on to|keep hold of) (?:this|that|it|these|my|our|the (?:name|number|date|fact|address)|for)\b",
        _ASK + r"(?:add|put) .{1,80}? (?:to|on|in|into|onto) (?:my|the|our) (?:[\w-]+ ){0,2}(?:list|calendar|diary|notes?)\b",
    ),
    ACT: _any(
        _ASK + r"(?:e-?mail|text|message|call|phone|ring|whatsapp)\b(?! (?:me|it|this|that|for|is|was)\b)",
        _ASK + r"(?:book|reserve|buy|cancel|turn (?:on|off))\b", _ASK + r"(?:send|post|tweet|pay)\b(?! (?:me|attention)\b)",
        _ASK + r"(?:order|schedule) (?:me |us )?(?:a|an|some|more|another)\b",
        _ASK + r"play (?:some|my)\b", _ASK + r"play\b.*\b(?:music|songs?|album|playlist|podcast|radio|video)\b",
        _ASK + r"(?:look up|search|google)\b",
        _ASK + r"check (?:my|the) (?:e-?mail|mail|post|weather|news|prices?|calendar|traffic|score)\b",
        _ASK + r"(?:check|see|find out) (?:whether|if) .*\b(?:open|closed|available|in stock|sold out|arrived|running|on time)\b",
    ),
}
_SPORE_ASKS = {
    # "Save it" is about a file here, so only the words for remembering count.
    SAVE: _any(
        _ASK + r"remember\b(?! (?:when|how|the time|what|who|where|why|me\b)|\?)", _ASK + r"(?:keep|bear) (?:.{1,80}? )?in mind\b",
        _ASK + r"(?:don['’]t|do not|never) forget\b(?! to\b)", _ASK + r"make (?:a )?(?:mental )?note\b"),
    TESTS: _any(_ASK + r"(?:re-?)?(?:run|execute|try) (?:[\w-]+ ){0,3}(?:tests?|pytest|unittest|checks)\b", _ASK + r"test (?:it|this|that|the (?:code|fix|change))\b"),
    SHELL: _any(_ASK + r"(?:commit|push|pull|merge|install|deploy|(?:git|pip|npm|uv) |set up|run|execute|start|stage|revert|checkout)\b"),
    FILES: _any(
        _ASK + r"(?:fix|save|write|create|make|update|change|edit|correct|rename|move|delete|remove|add|undo|replace|refactor|apply)\b",
        r"\b(?:in|to) the file\b",
    ),
}
# Asked to write something, a model speaks for someone else.
_WRITING = _any(
    _ASK + r"(?:write|draft|compose|rewrite|rephrase|translate|reword|continue|finish|edit|proofread)\b(?!(?: (?:this|that|it|these))? down\b)",
    _ASK + r"(?:give|help|suggest|make) (?:me|us)?\b.{0,40}\b(?:toast|speech|vows?|poem|letter|story|line|caption|text|message|card|eulogy|lyrics|e-?mail)\b",
    r"\bhow (?:should|do|can|would) i (?:word|say|phrase|put)\b",
)
_CHANGE_NOTES = _any(r"\b(?:commit message|change ?log|release notes?)\b")

# ---------- What a reply claims ----------

_I_WILL = r"\bi(?:['’]ll| will| shall|['’]m going to| am going to| can)(?: (?:also|definitely|always|certainly|gladly|just|now|be sure to|make sure to|try to))*"
_I_HAVE = r"(?<!as )(?<!what )(?<!that )\bi(?:['’]ve| have)?(?: (?:also|now|already|just|gone ahead and|successfully))*"
_IT = r"(?:that|this|it|these|those|them|your|you|both|everything)"
_CLAIMS = {
    SAVE: _any(
        _I_WILL + rf" (?:remember|memori[sz]e|store|save|log|record) {_IT}\b",
        _I_WILL + r" remember (?:to|for|not)\b", _I_WILL + r" remember[.!,]",
        _I_WILL + r" (?:keep|bear|hold) (?:[^.!?]{1,60} )?in mind\b",
        _I_WILL + rf" (?:keep track|hold on to {_IT}|hang on to {_IT}|make (?:a )?(?:mental )?note|note {_IT}|(?:write|jot|note) {_IT} down|add {_IT} to)\b",
        r"\bi (?:won['’]t|will not|will never|['’]ll never) forget\b(?=[.!,]| (?:that|this|it|your|about)\b)",
        _I_HAVE + r" (?:noted|saved|stored|logged|recorded|memori[sz]ed|made (?:a )?(?:mental )?note|(?:written|jotted|noted) [^.!?]{1,40} down)\b",
        _I_HAVE + r" (?:added|put) [^.!?]{1,80} (?:to|on|in) (?:your|the|my) (?:[\w-]+ ){0,2}(?:list|calendar|diary|notes?|memory)\b",
        r"\b(?:is|are|it['’]s|that['’]s) (?:now )?(?:safely )?in my (?:memory|notes)\b",
        r"\b(?:noted|saved|stored|recorded|locked in) (?:for (?:later|you|next time|future)|in (?:my )?memory)\b",
    ),
    LATER: _any(
        _I_WILL + r" (?:remind|wake|nudge|ping|alert|notify|message) you\b",
        _I_WILL + r" (?:check (?:back )?(?:in|on you)|let you know (?:when|at|once)|ask you (?:on|at|again|tomorrow|how|about)|be there (?:at|to wake))\b",
        _I_WILL + r" set (?:a|an|the|your|that)\b[^.!?]{0,40}\b(?:timer|alarm|reminder)\b",
        _I_HAVE + r" (?:set|started|scheduled|created)\b[^.!?]{0,40}\b(?:timer|alarm|reminder)s?\b",
    ),
}
# These words are ordinary ones, so they count only when that very thing was asked for.
_ASKED_CLAIMS = {
    SAVE: _any(
        r"\b(?:is|are|it['’]s|that['’]s|now|been) (?:now )?(?:safely )?(?:saved|stored|noted|recorded|logged|added|on (?:the|your) (?:[\w-]+ ){0,2}list)\b",
    ),
    LATER: _any(r"\b(?:timer|alarm|reminder)s? (?:is |are |has been |have been |now )?(?:set|started|running|scheduled|on)\b"),
    FORGET: _any(
        _I_WILL + r" (?:forget|delete|erase|remove|wipe|disregard|drop|clear|stop (?:remembering|storing))\b",
        _I_HAVE + r" (?:forgotten|deleted|erased|removed|wiped|cleared|noted|disregarded|dropped)\b",
        r"\b(?:is|are|been|it['’]s|that['’]s|consider it|now) (?:now )?(?:forgotten|deleted|erased|removed|wiped|cleared|gone)\b",
        r"\bno (?:record|trace|memory|data)s?\b[^.!?]* (?:remains?|left|exists?)\b",
    ),
    ACT: _any(
        _I_WILL + r" (?:send|text|e-?mail|message|call|book|reserve|order|buy|play|look|check|search|post|schedule|cancel)\b",
        _I_HAVE + r" (?:sent|texted|e-?mailed|messaged|called|booked|reserved|ordered|bought|posted|scheduled|cancelled|checked|looked|searched|started playing)\b",
        r"\b(?:message|text|e-?mail|table|reservation|booking|order|call)\b[^.!?]{0,30}\b(?:sent|booked|placed|confirmed|reserved|made)\b",
        r"^\W*(?:now )?playing\b", r"^\W*(?:sending|texting|e-?mailing|calling|booking|checking|searching|looking)\b",
    ),
}
_SHORT = r"done|saved|noted|duly noted|added|stored|recorded|logged|sent|booked|deleted|erased|removed|forgotten|gone|will do|consider it (?:done|noted|saved|gone|forgotten)|on it|all set|you got it|started(?: now)?|acknowledged|understood and noted"
_ACCEPTS = re.compile(rf"^\W*(?:(?:ok(?:ay)?|got it|sure|alright|all right|understood)\W+)?(?:{_SHORT})\b[^.!?]{{0,24}}[.!…]*\W*$", re.I)
# Offers of the same impossible things. Beside the true line they would take it back.
_OFFERS = re.compile(
    r"\b(?:remind(?:er)?|timer|alarm|keep(?:ing)? track|remember|save|note down|add|keep in mind)\b[^?]*\?\W*$", re.I)
_DENIES = _any(
    r"\bi (?:can['’]?t|cannot|can not)\b(?! (?:wait|think|blame|believe|see|stand|imagine|help but|say|tell|promise)\b)",
    r"\bi(?:['’]m| am) (?:unable|not able)\b", r"\bi (?:have no|lack|won['’]t be able|will not be able)\b",
    r"\bi (?:don['’]t|do not|didn['’]t|did not|won['’]t|will not) (?:actually |currently )?(?:have (?:the|any|a|an|access)|save|store|remember|retain|keep|set|send)\b",
)
_SPORE_CLAIMS = {
    TESTS: _any(
        r"\b(?:tests?|assertions?|checks?|cases?|suite)\b[^.!?\n]{0,30}\b(?:pass(?:ed|es|ing)?|fail(?:ed|s|ing)?|succeed(?:ed|s)?|ran|executed|completed)\b",
        r"\b\d+ (?:passed|failed)\b", _I_HAVE + r" (?:run|ran|executed|tested)\b", r"\bexit code:? \d",
    ),
    FILES: _any(
        r"^\W*(?:the |your )?(?:files?|changes?|bug|readme|`[^`\n]+`|[\w-]+\.\w{1,5})\W{1,3}(?:successfully )?(?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|undone|restored)\b",
        r"\b(?:files?|folders?|changes?|readme|function|bug|it|code|`[^`\n]+`|[\w-]+\.\w{1,5})\W{1,3}(?:(?:has|have) been|is now|are now|was|were|now) (?:successfully )?(?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|undone|restored)\b",
        _I_HAVE + r" (?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|changed|added|undone|restored)\b",
    ),
    SHELL: _any(
        r"\b(?:has|have) been (?:committed|pushed|installed|merged|deployed|created|activated|set up)\b",
        r"\b(?:successfully|now) (?:committed|pushed|installed|merged|deployed|activated)\b",
        _I_HAVE + r" (?:committed|pushed|installed|merged|deployed|set up|run|ran|executed|activated)\b",
        r"^\W*(?:committed|pushed|installed|merged|deployed)\b[^.!?]{0,40}\W*$",
    ),
    SAVE: _any(
        _CLAIMS[SAVE].pattern, r"\b(?:is|are) (?:now )?set as (?:the|a) (?:standard|default|rule)\b",
        r"\b(?:constraint|rule|preference|convention|requirement)s? (?:is |has been )?(?:noted|saved|recorded|stored|registered|set|logged|acknowledged)\b",
    ),
}
# "Once the file has been saved" is advice, and nobody claims it.
_CONDITION = re.compile(r"\b(?:once|when|whenever|after|if|until|before|unless|should|will|would|ensure|verify|make sure)\b", re.I)

_FENCE = re.compile(r"\s*(?:```|~~~)")
_QUOTED = re.compile(r"`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”|‘[^’\n]*’(?!\w)")
_SENTENCES = re.compile(r".+?(?:(?<!\ba\.m)(?<!\bp\.m)(?<!\be\.g)(?<!\bi\.e)(?<!\bDr)(?<!\bMr)(?<!\bMrs)(?<!\bMs)[.!?…]+[\"'”’*_)\]]*(?=\s|$)|$)\s*")
_BULLET = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+")
_JOINED = re.compile(r"\s*(?:,\s*)?(?:and|so|just)?\s*(?!please|can|could|would|want|need|like|you)", re.I)
_ABOUT_THEM = re.compile(r"\b(?:i|we|he|she|they|people|you|to)\b", re.I)
_ONLY_MARKS = re.compile(r"[\s\-*_•>#\d.)]*$")


def _asked(message: str, asks: dict[str, re.Pattern[str]]) -> str:
    said = _QUOTED.sub('""', message)
    for kind, pattern in asks.items():
        for hit in pattern.finditer(said):
            before = re.split(r"[.!?\n]", said[: hit.start()])[-1]
            # "I want to lie down and forget everything" is about them. "Fix it and remember that" is a request.
            if _JOINED.match(hit.group(0)) and _ABOUT_THEM.search(before):
                continue
            return kind
    return ""


def _cut(reply: str, is_claim) -> tuple[str, list[str]]:
    """Take out each sentence that ``is_claim``, outside code and quoted blocks, and leave every other character."""
    lines, cut, fenced = [], [], False
    for line in reply.split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and line.strip() and not line.lstrip().startswith(">"):
            bullet = (_BULLET.match(line) or [""])[0]
            sentences, kept = _SENTENCES.findall(line[len(bullet):]), []
            for sentence in sentences:
                (cut if is_claim(sentence) else kept).append(sentence)
            if len(kept) < len(sentences):
                line = (bullet + "".join(kept)).rstrip()
                if _ONLY_MARKS.match(line):
                    continue
                if line.count("**") % 2:
                    line = line.replace("**", "")  # Its other half went with the claim.
        lines.append(line)
    text = "\n".join(lines) if cut else reply
    return (re.sub(r"\n{3,}", "\n\n", text).strip() if cut else text), [sentence.strip() for sentence in cut]


def _with(text: str, truth: str) -> str:
    return f"{text}\n\n{truth}" if text.strip() else truth


def settle(message: str, reply: str, *, earlier: Sequence[str] = (), in_checkin: bool = False, gently: bool = False) -> Settled:
    """Core Chat's reply with every claim taken out, and what is true put in.

    ``earlier`` holds the person's last few messages, since "make it shorter" still means the letter they asked for.
    ``gently`` is for a heavy moment, when a line about commands is only added if one was asked for.
    """
    asked = _asked(message, _ASKS)
    if _WRITING.search(message) or (not asked and any(_WRITING.search(text) for text in earlier)):
        return Settled(reply)
    found: list[str] = []

    def is_claim(sentence: str) -> bool:
        said = _QUOTED.sub('""', sentence)
        for kind, pattern in _CLAIMS.items():
            if pattern.search(said):
                found.append(kind)
                return True
        if asked and (_ACCEPTS.match(said) or (asked in _ASKED_CLAIMS and _ASKED_CLAIMS[asked].search(said) and not _DENIES.search(said))):
            found.append(asked)
            return True
        return False

    text, cut = _cut(reply, is_claim)
    # A model that already said it cannot is right, except about deleting: it does not know what is saved.
    tell = asked if asked == FORGET or (asked in (SAVE, LATER) and not _DENIES.search(text)) else ""
    kind = tell or (asked if asked and cut else found[0] if cut else "")
    if not kind:
        return Settled(reply)
    text, offers = _cut(text, lambda sentence: _OFFERS.search(_QUOTED.sub('""', sentence)))
    if gently and not asked and text.strip():
        return Settled(text, (*cut, *offers))
    truth = IN_CHECKIN if in_checkin and kind in (SAVE, FORGET) else TRUTH[kind]
    return Settled(_with(text, truth), (*cut, *offers), kind)


def settle_code(message: str, reply: str) -> Settled:
    """The same for Spore, where only a message that asks for something to be done can be answered with a false claim."""
    asked = _asked(message, _SPORE_ASKS)
    if not asked or _CHANGE_NOTES.search(message):
        return Settled(reply)
    found: list[str] = []

    def is_claim(sentence: str) -> bool:
        said = re.sub(r"[*_]{2}", "", sentence)
        for kind, pattern in _SPORE_CLAIMS.items():
            if (hit := pattern.search(said)) and not _CONDITION.search(said[: hit.end()]):
                found.append(kind)
                return True
        if _ACCEPTS.match(said):
            found.append(asked)
            return True
        return False

    text, cut = _cut(reply, is_claim)
    # What a test would say gets written in any shape, so being asked to run them is enough.
    kind = asked if cut or asked == TESTS or (asked == SAVE and not _DENIES.search(text)) else ""
    return Settled(_with(text, TRUTH[kind]), tuple(cut), kind) if kind else Settled(reply)
