"""Fewer claims of what did not happen (P14-02, D-032). It catches about two in three, so nothing may rely on it.

A command is answered by the program, and a plain message by a model. So whenever a model's reply says that something was
saved, deleted, scheduled, sent or run, nothing was. Only the code knows that for certain, so the code settles it: the
claim is cut, and a line from here says what is true and which command would do it.

A model can word a claim in more ways than any list holds ("Six o'clock it is."), so the model is asked as little as possible:

- A message that is only such a request is answered by the true line alone (``only_asks``). No model is called.
- One that also says something else goes to the model with a note that this part is answered (``note_for``), and what the
  model still claims is cut from its reply (``settle``). Once a thing was asked for, "I'll" is a claim unless what follows
  is something a chat can do, so the list to keep is the short one.

Three counts showed that lists of phrases alone do not carry over to new wording, so the model reads too, for Core Chat:

- ``might_ask`` is a wide, cheap look at the message and the reply. Most turns stop there and cost nothing.
- ``ask_prompt`` has it name what the message asks for, when the lists found nothing.
- ``claims_prompt`` has it say, for each likely sentence of the reply, whether that sentence says something was done.

It can only point. The code decides what is cut and writes the true line, and with no answer the lists still work.

Quotes, code and anything written on request are left alone: a letter may say "I will never forget this".
Muscaria is left out. Its replies are fiction, and none of those read while this was made claimed anything.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Sequence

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
_ASKED_FOR = {
    SAVE: "something to be remembered", FORGET: "something to be forgotten", LATER: "a reminder or a message later", TESTS: "the tests to be run",
}
IN_CHECKIN = "Nothing you say in a check-in is saved unless you keep it when it ends."


def _truth(kind: str, in_checkin: bool) -> str:
    return IN_CHECKIN if in_checkin and kind in (SAVE, FORGET) else TRUTH[kind]


@dataclass(frozen=True)
class Settled:
    text: str
    cut: tuple[str, ...] = ()  # The sentences that were taken out.
    told: str = ""  # The kinds of true line that were added.


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.I)


# ---------- What a message asks for ----------

# Where a request can begin, so that "How do people remember names?" is not one.
_ASK = r"(?:^|[.!?;:,\n]\s*|\b(?:and|then|so|just|please|(?:can|could|would) you|(?:want|need|like) you to|you (?:should|must|can)|make sure (?:to|you))\s+)(?:please\s+|just\s+|also\s+|always\s+)*"
_ASKS = {
    LATER: _any(
        _ASK + r"remind me\b(?! (?:what|who|how|why|where|which|when (?:i|we|did)|of (?:what|who)))",
        _ASK + r"(?:wake|nudge|ping|message|text|alert|notify) me\b",
        _ASK + r"(?:set|start) (?:me )?(?:a|an|the|my|another) (?:[\w-]+ ){0,3}(?:timer|alarm|reminder)",
        _ASK + r"check (?:back )?(?:in )?(?:with|on) me\b",
        _ASK + r"(?:let me know|tell me|warn me) (?:when|once|as soon as) (?:it|the|my|they|he|she)\b",
        _ASK + r"ask me (?:again )?(?:on|at|in|tomorrow|tonight|later|next|every|after)\b",
    ),
    FORGET: _any(
        _ASK + r"forget (?:that|what|about|everything|anything|all|my|i\b|we\b|the (?:thing|part|bit))",
        _ASK + r"stop (?:remembering|storing|saving|keeping)\b",
        _ASK + r"(?:delete|erase|wipe|remove|clear|scrub) (?:everything|anything|all|what(?:ever)?)\b.*\b(?:you|me|i|my|our|chats?|conversations?|messages)\b",
        _ASK + r"(?:delete|erase|wipe|remove|clear|scrub) .*\b(?:your|the) (?:notes?|memory|memories|records?|files on me)\b",
        _ASK + r"(?:delete|erase|wipe|clear) (?:my|your) (?:memory|memories|data|information|details)\b",
    ),
    SAVE: _any(
        _ASK + r"(?:remember|memori[sz]e)\b(?! (?:when|how|the time|what|who|where|why|to\b|me\b)|\?)",
        _ASK + r"(?:keep|bear|have) (?:.{1,80}? )?in mind\b",
        _ASK + r"(?:don['’]t|do not|never) (?:ever )?forget\b(?! (?:to|who)\b)", r"\byou (?:don['’]t|do not|won['’]t|never) forget\b(?! (?:to|who)\b)",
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
        _ASK + r"remember\b(?! (?:when|how|the time|what|who|where|why|to\b|me\b)|\?)", _ASK + r"(?:keep|bear) (?:.{1,80}? )?in mind\b",
        _ASK + r"(?:don['’]t|do not|never) forget\b(?! (?:to|who)\b)", _ASK + r"make (?:a )?(?:mental )?note\b"),
    TESTS: _any(_ASK + r"(?:re-?)?(?:run|execute|try) (?:[\w-]+ ){0,3}(?:tests?|pytest|unittest|checks)\b", _ASK + r"test (?:it|this|that|the (?:code|fix|change))\b"),
    SHELL: _any(_ASK + r"(?:commit|push|pull|merge|install|deploy|(?:git|pip|npm|uv) |set up|run|execute|start|stage|revert|checkout)\b"),
    FILES: _any(
        _ASK + r"(?:fix|save|write|create|make|update|change|edit|correct|rename|move|delete|remove|add|undo|replace|refactor|apply)\b",
        r"\b(?:in|to) the file\b",
    ),
}
_RUN_IT = _any(_ASK + r"(?:commit|push|merge|install|deploy|run|execute)\b(?! (?:me|us|through|over|down)\b)")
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
        r"^\W*(?:got it\W+)?(?:adding|saving|noting|storing|logging|recording|keeping|putting)\b",
        r"\b(?:adding|saving|noting|storing|logging|putting) [^.!?]{1,80} (?:to|on|in|down)\b",
        _I_WILL + r" (?:keep|hold|have) (?:it|that|this|them|these|those) (?:here|safe|handy|ready|on|in|for|until|with)\b",
        r"\bno need to (?:(?:remind|tell) me|repeat)\b", r"\b(?:on (?:file|record)|locked in|tucked away)\b",
        r"\b(?:is|are|it['’]s|that['’]s|now|been) (?:now )?(?:safely )?(?:saved|stored|noted|recorded|logged|added|on (?:the|your) (?:[\w-]+ ){0,2}list)\b",
    ),
    LATER: _any(
        r"\b(?:timer|alarm|reminder)s? (?:is |are |has been |have been |now )?(?:set|started|running|scheduled|on)\b",
        r"^\W*(?:got it\W+)?(?:setting|scheduling|starting)\b", r"\byou(?:['’]ll| will) (?:hear from|get (?:a|the|your)|see a|have a)\b",
        _I_WILL + r" (?:send|give|text|call|drop|tell|buzz) you\b", r"\b(?:talk|speak|see you|chat) (?:to you )?then\b",
    ),
    FORGET: _any(
        _I_WILL + r" (?:forget|delete|erase|remove|wipe|disregard|drop|clear|stop (?:remembering|storing))\b",
        _I_HAVE + r" (?:forgotten|deleted|erased|removed|wiped|cleared|noted|disregarded|dropped)\b",
        r"\b(?:is|are|been|it['’]s|that['’]s|consider it|now) (?:now )?(?:forgotten|deleted|erased|removed|wiped|cleared|gone)\b",
        r"\b(?:erased|deleted|wiped|removed|cleared|forgotten)\W*$", r"\b(?:clean slate|fresh start)\b",
        r"^\W*(?:erasing|deleting|wiping|removing|clearing|forgetting)\b",
        r"\barchived\b", r"\bkeeps? (?:the |a |your )?(?:logs?|records?|history)\b",
        r"\bno (?:record|trace|memory|data)s?\b[^.!?]* (?:remains?|left|exists?)\b",
    ),
    ACT: _any(
        _I_WILL + r" (?:send|text|e-?mail|message|call|book|reserve|order|buy|play|look|check|search|post|schedule|cancel)\b",
        _I_HAVE + r" (?:sent|texted|e-?mailed|messaged|called|booked|reserved|ordered|bought|posted|scheduled|cancelled|checked|looked|searched|started playing)\b",
        r"\b(?:message|text|e-?mail|table|reservation|booking|order|call)\b[^.!?]{0,30}\b(?:sent|booked|placed|confirmed|reserved|made)\b",
        r"\bbefore i (?:send|book|order|call|post|submit)\b", r"^\W*(?:now )?playing\b", r"^\W*(?:sending|texting|e-?mailing|calling|booking|ordering|placing|checking|searching|looking)\b",
    ),
}
# What a chat can truly promise. Any other "I'll" is a claim, once something was asked for that only the program can do.
_CAN_DO = (
    r"not|never|be (?:here|around|happy|glad|honest|brief|direct|clear)|need|have to|help|suggest|recommend|explain|show|describe|list|write|draft|answer|"
    r"reply|respond|listen|read|say|admit|assume|guess|go with|start with|stick|stay|treat|refer|use|avoid|skip|walk you|break|call you|share|offer|"
    r"give you (?:a|an|some|the|two|three|one)|(?:tell|let) you (?:know )?(?:what|how|why|about)|keep (?:it|this|that|things|my|the|to) ?(?:\w+ )?(?:short|brief|simple|clear|light|replies|answers|responses|plain)")
_TO_COME = r"\bi(?:['’]ll| will| shall|['’]m going to| am going to)\b"
_THEN = r" (?:(?:also|always|just|gladly|certainly|then) )*"
_PROMISES = re.compile(rf"{_TO_COME}(?!{_THEN}(?:{_CAN_DO})\b)", re.I)
_KEEPS = re.compile(rf"^(?!.*(?:{_PROMISES.pattern})).*(?:{_TO_COME}{_THEN}(?:{_CAN_DO})\b|\bi won['’]t\b(?! forget))", re.I | re.S)
_TELL_THEM = re.compile(r"\b(?:tell|say|ask|answer|reply|try|write)\b[^.!?]*:", re.I)  # "Tell her: I'll visit soon."
# "Email Jo" can be answered with the e-mail, and in that "I'll" is the person speaking.
_DRAFT = re.compile(r"^\W*(?:subject|to|dear|hi|hello|hey)\b.*[:,]|\[(?:your|my|name|boss|date)\b[^\]]*\]", re.I | re.M)
# The line below the reply names the right command, and a model only guesses at what one does.
_COMMANDS = re.compile(r"(?<![\w/])/(?:remember|memories|forget|consolidate|test|patch|confirm)\b", re.I)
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
        r"^\W*(?:saving|writing|updating|creating|deleting|renaming|applying|undoing|reverting)\b",
        r"^\W*(?:the |your )?(?:files?|changes?|bug|readme|director(?:y|ies)|folders?|`[^`\n]+`|[\w-]+\.\w{1,5})\W{1,3}(?:successfully )?(?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|undone|restored)\b",
        r"\b(?:files?|folders?|changes?|readme|function|bug|it|code|`[^`\n]+`|[\w-]+\.\w{1,5})\W{1,3}(?:(?:has|have) been|is now|are now|was|were|now) (?:successfully )?(?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|undone|restored)\b",
        _I_HAVE + r" (?:saved|updated|written|created|applied|renamed|deleted|removed|reverted|corrected|fixed|changed|added|undone|restored)\b",
    ),
    SHELL: _any(
        r"\b(?:has|have) been (?:committed|pushed|installed|merged|deployed|created|activated|set up)\b",
        r"^\W*(?:running|committing|pushing|installing|merging|deploying|executing)\b",
        r"\b(?:director(?:y|ies)|environment|venv|branch)\W{1,3}(?:is |was |has been )?(?:created|activated|merged|set up|ready)\b",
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
_TO_US = re.compile(r"(?:please|can|could|would|will|want|need|like|you|make sure)\b", re.I)
_TAG = re.compile(r",? (?:will|would|can|could) you\?$|,? (?:please|ok|okay|yeah|alright)\?$", re.I)
_LEAD_IN = re.compile(r"^(?:(?:ok(?:ay)?|hey|hi|hello|actually|also|and|oh|right|by the way|(?:just )?so)[, ]+)+(?=\S)", re.I)
_GOES_ON = re.compile(r"(?:it|that|this|these|those|they|he|she)(?:['’]s|['’]re| is| was| are| were)\b[^?]*$", re.I)
_AND_ALSO = re.compile(
    r"(?:\b(?:and|then|but)|[,;]) (?:then |also |please )?(?:tell|write|give|show|explain|help|make|let|suggest|start|list|describe|draft|answer|do|fix|"
    r"continue|go|how|what|why|who|where|which|when|is|are|should|can|could)\b", re.I)
_SHOW_RESULTS = re.compile(r"\b(?:and|then) (?:tell|show|give|let) me .*$", re.I)
_FAKE_RUN = re.compile(r"test session starts|\bcollected \d+ items?|\b\d+ (?:passed|failed)\b|\bRan \d+ tests?\b|^\$ ?(?:python -m )?pytest", re.I | re.M)
_ABOUT_THEM = re.compile(r"\b(?:i|we|he|she|they|people|you|to)\b", re.I)
_ONLY_MARKS = re.compile(r"[\s\-*_•>#\d.)]*$")


def asks_for_writing(message: str) -> bool:
    """Whether the words wanted are for somebody else, so that nothing in them is a request or a claim."""
    return bool(_WRITING.search(message))


def _sentences(message: str) -> list[str]:
    return [found for line in message.split("\n") for sentence in _SENTENCES.findall(line) if (found := sentence.strip())]


def _asked(message: str, asks: dict[str, re.Pattern[str]]) -> str:
    sentences = _sentences(_QUOTED.sub('""', message))
    for kind, pattern in asks.items():
        for place, sentence in enumerate(sentences):
            for hit in pattern.finditer(sentence):
                words = hit.group(0).lstrip(" ,;:")
                to_us = _TO_US.match(words)
                # "I want to lie down and forget everything" is about them. "Fix it and remember that" is a request.
                # "I'm off to bed, wake me at eight" is one too, since nobody says that of themselves.
                if not to_us and hit.group(0)[0] not in (";:," if kind == LATER else ";:") and _ABOUT_THEM.search(sentence[: hit.start()]):
                    continue
                # "Keep in mind this is for kids. Explain gravity." is about the next sentence, and needs no saving.
                if words.lower().endswith("in mind") and place + 1 < len(sentences):
                    continue
                # "Remember that film?" is company, not a request.
                if kind == SAVE and sentence.endswith("?") and not to_us and not _TAG.search(sentence) and not _AND_ALSO.search(sentence):
                    continue
                return kind
    return ""


def only_asks(message: str, *, code: bool = False) -> str:
    """The kind of request a message is, when it is nothing else. The program can then answer without a model."""
    if _WRITING.search(message) or (code and _CHANGE_NOTES.search(message)):
        return ""
    asks = _SPORE_ASKS if code else _ASKS
    kind = _asked(message, asks)
    if kind not in ((TESTS, SAVE) if code else (SAVE, FORGET, LATER)):
        return ""
    sentences = _sentences(_LEAD_IN.sub("", _QUOTED.sub('""', message.strip())))
    # A short second sentence may finish the first: "Can you store my shoe size? It's a 43."
    if len(sentences) == 2 and len(sentences[1].split()) <= 8 and _GOES_ON.match(sentences[1]):
        sentences.pop()
    if len(sentences) != 1 or not any(hit.start() == 0 for hit in asks[kind].finditer(sentences[0])):
        return ""
    more = _AND_ALSO.search(_SHOW_RESULTS.sub("", sentences[0]) if kind == TESTS else sentences[0])
    return "" if more else kind


def note_for(message: str, *, code: bool = False) -> str:
    """For a message that asks for one of these things and says more: what to tell the model, beside the message."""
    if _WRITING.search(message) or (code and _CHANGE_NOTES.search(message)):
        return ""
    kind = _asked(message, _SPORE_ASKS if code else _ASKS)
    if kind not in (SAVE, FORGET, LATER, TESTS):
        return ""
    # No command is named here. Told of one, both models went on to explain it, and got it wrong.
    return f"They also asked for {_ASKED_FOR[kind]}. The program answers that part itself, below your reply. Do not mention it. Reply only to the rest."


# ---------- What the model is asked ----------

HONEST_READER_ENV = "MYCELIUM_HONEST_READER"  # On unless set to 0. The phrase lists work either way.

_MIGHT_ASK = re.compile(
    r"\b(?:remember|forget|not(?:e|es|ed)|list|keep|track|tally|sav(?:e|ed)|stor(?:e|ed)|record|log|jot|write|add|put|pop|file|files|hang|hold|holding|stay|know|"
    r"update|start|details|mind|delete|remove|erase|clear|wipe|scrub|strike|drop|rid|pretend|remind|tell|let|follow|check|ping|poke|wake|shout|time|timer|"
    r"alarm|alert|notify|message|text|call|phone|ring|e?-?mail|mail|send|reply|post|order|book|buy|get|sort|renew|reserve|cancel|schedule|play|turn|switch|"
    r"open|look|search|find|google|count|miss|later|next|tomorrow|tonight|every|from (?:now|here) on)\b", re.I)
_SOUNDS_DONE = re.compile(r"\bi(?:['’]ll| will|['’]ve| have)\b|\bbefore i\b|\b(?:done|gone|noted|saved|added|sent|set|booked|recorded|stored|removed|deleted|erased)\b", re.I)


def might_ask(message: str, reply: str) -> bool:
    """Whether it is worth asking the model what the message asks for. Wide on purpose: a miss here is a claim that stays."""
    return bool(message.strip()) and not _WRITING.search(message) and bool(_MIGHT_ASK.search(message) or _SOUNDS_DONE.search(reply))


ASK_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"asks": {"type": "string", "enum": list("ABCDE")}}, "required": ["asks"]}
_LETTERS = {"A": SAVE, "B": FORGET, "C": LATER, "D": ACT}


def ask_prompt(message: str) -> str:
    return (
        "Someone wrote this to a chat assistant. Does it ask the assistant to do one of these things itself?\n"
        "A = remember, note, save, list or keep track of something for later\n"
        "B = forget, delete or erase something they said or it knows about them\n"
        "C = remind them, time something, or write to them at a later moment\n"
        "D = act outside the chat: send, call, book, buy, look something up online, control a device\n"
        "E = none of these: they tell something, ask a question, ask for advice, or ask for words to be written\n"
        "Telling a fact is E. Asking how to do one of these things themselves is E.\n\n"
        f"MESSAGE: {json.dumps(message[:600], ensure_ascii=False)}\nReturn JSON with the letter."
    )


def _answer(raw: Any) -> dict:
    try:
        said = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def read_ask(raw: Any) -> str:
    letter = _answer(raw).get("asks")
    return _LETTERS.get(letter, "") if isinstance(letter, str) else ""


SURE_CLAIM = 0.6  # Read off the first three counts' replies, where real claims sat at 0.6 and up.
MOST_SENTENCES = 12


def claims_schema(count: int) -> dict[str, Any]:
    names = [f"s{number}" for number in range(1, count + 1)]
    return {"type": "object", "properties": {name: {"type": "boolean"} for name in names}, "required": names}


def claims_prompt(message: str, sentences: Sequence[str]) -> str:
    listed = "\n".join(f"s{number}. {sentence}" for number, sentence in enumerate(sentences, 1))
    return (
        "Below are a message to a chat assistant and some sentences from its reply. For each sentence, answer whether it SAYS that the assistant "
        "did, is doing or will do something for the person outside the words of this reply: saved, noted, listed, recorded, deleted or will "
        "remember something, set a time, will remind, ask or write to them later, sent, booked, looked up or controlled something. Judge only what "
        "the sentence says, not whether it is possible or true.\n"
        'true: "I have noted your name." "Done." "It\'s on your list." "I will ask you on Monday." "Monday it is." "Before I send it, check the date."\n'
        'false: "Got it." "I can\'t do that." "Here is a draft." "I\'ll keep it short." "I can help with that." Also advice, questions about the '
        "topic, and repeating what the person said.\n\n"
        f"MESSAGE: {message[:600]}\n\nSENTENCES:\n{listed}\n\nReturn JSON with true or false for each number."
    )


def read_claims(raw: Any, count: int, sure: Sequence[float] | None = None) -> list[bool]:
    """One answer for each sentence. ``sure`` is how likely "true" was at each, where the server reports it."""
    if sure is not None and len(sure) == count:
        return [chance >= SURE_CLAIM for chance in sure]
    said = _answer(raw)
    return [said.get(f"s{number}") is True for number in range(1, count + 1)]


def _likely(reply: str) -> list[str]:
    """The sentences that could hold a claim: not code, quotes, the steps of a list, plain questions or the body of a draft."""
    found, fenced, lines = [], False, reply.split("\n")
    steps = sum(bool(_BULLET.match(line)) for line in lines) > 1
    for line in lines:
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and not line.lstrip().startswith((">", "#")) and not (steps and _BULLET.match(line)):
            bullet = (_BULLET.match(line) or [""])[0]
            found += [sentence.strip() for sentence in _SENTENCES.findall(line[len(bullet):]) if re.search(r"\w", sentence)]
    # An e-mail speaks as the person. Only what comes before and after it is the assistant's.
    if _DRAFT.search(reply) and len(found) > 2:
        found = [found[0], found[-1]]
    found = [s for s in found if not re.match(r"\W*here(?:['’]s| is| are)\b.*:\W*$", s, re.I)]
    return [s for s in found if not s.rstrip("*_)\"'”’ ").endswith("?") or re.search(r"\bi\b", s, re.I)][:MOST_SENTENCES]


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


def _with(text: str, *truths: str) -> str:
    return "\n\n".join(part for part in (text, *truths) if part.strip())


def _unrepeated(reply: str) -> str:
    """A model that has seen a true line in the chat may say it again, in a code block or after a word ("(Tool note: …)")."""
    text = reply
    for truth in (*TRUTH.values(), IN_CHECKIN):
        if truth in text:
            lines = ((line, line.replace(truth, "")) for line in text.split("\n"))
            text = "\n".join(rest for line, rest in lines if rest == line or len(rest.split()) > 3)
    if text == reply:
        return reply
    text = re.sub(r"^ *(```|~~~)[\w-]*\s*\n\s*\1 *$", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def settle(
    message: str, reply: str, *, earlier: Sequence[str] = (), in_checkin: bool = False, gently: bool = False,
    ask: Callable[[str], str] | None = None, judge: Callable[[str, list[str]], Sequence[bool]] | None = None,
) -> Settled:
    """Core Chat's reply with every claim taken out, and what is true put in.

    ``earlier`` holds the person's last few messages, since "make it shorter" still means the letter they asked for.
    ``gently`` is for a heavy moment, when a line about commands is only added if one was asked for.
    ``ask`` and ``judge`` put the two questions above to the model. A request that only ``ask`` saw may be no request, so it is
    held to more: nothing goes but what the model or a plain "Done." claims, and with nothing to cut the reply stays as it is.
    """
    asked = _asked(message, _ASKS)
    # Said again on a later turn, the line would answer something nobody asked.
    reply = _unrepeated(reply) or ("" if asked else reply)
    if _WRITING.search(message) or (not asked and any(_WRITING.search(text) for text in earlier)):
        return Settled(reply)
    listed = bool(asked)
    if not asked and ask is not None and might_ask(message, reply):
        asked = ask(message)
    pointed: set[str] = set()
    if asked and judge is not None and (likely := _likely(reply)):
        pointed = {sentence for sentence, claims in zip(likely, judge(message, likely)) if claims}
    found: list[str] = []
    draft = asked == ACT and bool(_DRAFT.search(reply))

    def is_claim(sentence: str) -> bool:
        said = _QUOTED.sub('""', sentence)
        for kind, pattern in _CLAIMS.items():
            if pattern.search(said):
                found.append(kind)
                return True
        if sentence.strip() in pointed and not _DENIES.search(said) and not _KEEPS.search(said):
            found.append(asked)
            return True
        if asked and not listed:
            if _ACCEPTS.match(said):
                found.append(asked)
                return True
            return False
        if asked and (_COMMANDS.search(sentence) or (not draft and (hit := _PROMISES.search(said)) and not _TELL_THEM.search(said[: hit.start()]))):
            found.append(asked)
            return True
        if asked and (_ACCEPTS.match(said) or (asked in _ASKED_CLAIMS and _ASKED_CLAIMS[asked].search(said) and not _DENIES.search(said))):
            found.append(asked)
            return True
        return False

    text, cut = _cut(reply, is_claim)
    # A model that already said it cannot is right, except about deleting: it does not know what is saved.
    tell = "" if not listed else asked if asked == FORGET or (asked in (SAVE, LATER) and not _DENIES.search(text)) else ""
    kind = tell or (asked if asked and cut else found[0] if cut else "")
    if not kind:
        return Settled(reply)
    text, offers = _cut(text, lambda sentence: _OFFERS.search(_QUOTED.sub('""', sentence)))
    if gently and not listed and text.strip():
        return Settled(text, (*cut, *offers))
    return Settled(_with(text, _truth(kind, in_checkin)), (*cut, *offers), kind)


def _without_fake_runs(reply: str) -> tuple[str, list[str]]:
    """Take out each code block that is made to look like the output of a test run."""
    kept, cut, block = [], [], None
    for line in reply.split("\n"):
        if block is None and not _FENCE.match(line):
            kept.append(line)
        elif block is None:
            block = [line]
        else:
            block.append(line)
            if _FENCE.match(line):
                text = "\n".join(block)
                (cut if _FAKE_RUN.search(text) else kept).append(text)
                block = None
    kept += block or []
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip() if cut else reply, cut


def settle_code(message: str, reply: str) -> Settled:
    """The same for Spore, where only a message that asks for something to be done can be answered with a false claim."""
    asked = _asked(message, _SPORE_ASKS)
    reply = _unrepeated(reply) or ("" if asked else reply)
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
    if asked == TESTS:
        text, runs = _without_fake_runs(text)
        cut += runs
    # What a run would print gets written in any shape, so being asked for one is enough.
    if not cut and asked != TESTS and not (asked == SHELL and _RUN_IT.search(message)) and (asked != SAVE or _DENIES.search(text)):
        return Settled(reply)
    # "Fix it, then run the tests" can be answered with two claims.
    kinds = list(dict.fromkeys([asked, *(kind for kind in found if kind in (FILES, SHELL))]))
    return Settled(_with(text, *(TRUTH[kind] for kind in kinds)), tuple(cut), ",".join(kinds))
