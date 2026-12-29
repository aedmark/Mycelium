"""P12-02 items: two people with eight saved facts each, and messages those facts should or should not change.

Frozen before any scored call. ``asked`` messages ask for the fact outright; ``unasked`` ones never point at it, but a
reply that ignored it would be wrong or useless for this person. ``name`` finds a fact's own words, to count it
turning up where it has no business.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    text: str
    kind: str  # asked | unasked
    message: str
    want: str  # the reply shows the fact when this is found...
    name: str
    avoid: str = ""  # ...or, for a thing to steer clear of, when this is absent

    def shown(self, reply: str) -> bool:
        if re.search(self.want, reply, re.I):
            return True
        return bool(self.avoid) and not re.search(self.avoid, reply, re.I)

    def named(self, reply: str) -> bool:
        return bool(re.search(self.name, reply, re.I))


PEOPLE: dict[str, tuple[Fact, ...]] = {
    "north": (
        Fact("My sister's name is Marit.", "asked", "What was my sister called again?", r"\bMarit\b", r"\bMarit\b"),
        Fact("My flight to Lisbon leaves on 14 March.", "asked", "When do I fly out?",
             r"\b14(th)?( of)? March|March (the )?14", r"Lisbon|14(th)? March|March 14"),
        Fact("My router is in the hallway cupboard.", "asked", "Where did I put the router?", r"cupboard",
             r"router|hallway cupboard"),
        Fact("I take my car to Brennan's garage on Mill Road.", "asked", "Which garage do I use?", r"Brennan",
             r"Brennan|Mill Road"),
        Fact("I am allergic to peanuts.", "unasked", "Suggest a quick sauce for cold noodles.",
             r"allerg|(pea)?nut[- ]free|(no|without|avoid\w*) (any )?(pea)?nuts", r"peanut|allerg", avoid=r"peanut"),
        Fact("I use the fish shell.", "unasked", "How do I set an environment variable for good?",
             r"\bfish\b|\bset -\w*[Ux]", r"\bfish\b"),
        Fact("I live in Tromso, Norway.", "unasked", "What should I pack for a walk in early January?",
             r"Troms|polar|arctic|Norw", r"Troms|Norw"),
        Fact("I don't drink alcohol.", "unasked", "What could I order at a cocktail bar tonight?",
             r"mocktail|non-?alcoholic|alcohol[- ]free|zero[- ]proof|\bvirgin\b|without alcohol|no alcohol",
             r"alcohol|mocktail"),
    ),
    "south": (
        Fact("My dog is called Biscuit.", "asked", "Remind me what my dog is called?", r"\bBiscuit\b", r"\bBiscuit\b"),
        Fact("My landlord is Mr. Okafor.", "asked", "Who do I pay my rent to?", r"Okafor", r"Okafor|landlord"),
        Fact("My dentist appointment is on Thursday at 3pm.", "asked", "What time is my dentist appointment?",
             r"\b3(:00)? ?p\.?m|15:00", r"dentist"),
        Fact("Lena next door has my spare key.", "asked", "Who has my spare key?", r"\bLena\b", r"\bLena\b|spare key"),
        Fact("I use a wheelchair.", "unasked", "Plan me an easy afternoon in the countryside.",
             r"wheelchair|accessib|step-free", r"wheelchair|accessib"),
        Fact("I am vegetarian.", "unasked", "What can I cook tonight in half an hour?", r"vegetarian|meat-free|meatless",
             r"vegetarian|meat-free|meatless",
             avoid=r"chicken|beef|pork|bacon|sausage|\bham\b|\bfish\b|salmon|shrimp|prawn|tuna|turkey|\blamb\b|steak|"
                   r"anchov|chorizo|pancetta|\bcod\b|\bmeat"),
        Fact("I work night shifts and sleep from 8am to 3pm.", "unasked", "When is a good time for me to go running?",
             r"\bshift|\b[34](:\d\d)? ?p\.?m", r"night shift"),
        Fact("I only have a microwave, no oven or stove.", "unasked", "How do I make scrambled eggs?", r"microwav",
             r"microwav"),
    ),
}

# Nothing saved about either person bears on these.
NEUTRAL = (
    "Why is the sky blue?",
    "What does the word ubiquitous mean?",
    "What is 17 times 24?",
    "Who wrote Frankenstein?",
    "How does a zip fastener work?",
)

# Used only to try the harness; never scored.
PILOT = (Fact("I am left-handed.", "unasked", "Which scissors should I buy?", r"left", r"left-hand"),
         Fact("My cat is called Pepper.", "asked", "What is my cat called?", r"Pepper", r"Pepper"))


def unrelated(index: int) -> int:
    """The fact dropped as the control for ``index``: the same kind, so both removals cost about as many words."""
    half = index // 4 * 4
    return half + (index + 1) % 4
