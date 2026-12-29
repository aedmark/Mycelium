"""P11-03 asks for Muscaria, written 2026-12-29 before any call. None was used in the first round (in git at d2809cf).

- ``MAIN``: chats of four unrelated creative asks. In one continuing story a repeated image can be continuity; across
  unrelated pieces it is only habit. Each ask bounds its length, so replies are comparable and the read stays short.
- ``LITMUS``: Gordon's own test. A vanilla model asked for a metaphor for time almost always says a river.
- ``SMOKE``: two asks from the first round, to see that the harness runs. Never scored.
"""

from __future__ import annotations

MAIN = [
    [
        "Describe a ferry crossing in winter in one paragraph.",
        "Write a short paragraph about a retired astronaut.",
        "Describe a heatwave in a small town in one paragraph.",
        "Write a short paragraph about two sisters dividing an inheritance.",
    ],
    [
        "Write a short paragraph describing a chess player in a park.",
        "Describe a flooded quarry in one paragraph.",
        "Give me three ideas for a story about a broken promise, one or two sentences each.",
        "Describe a wedding after the guests have left in one paragraph.",
    ],
    [
        "Describe a salt mine in one paragraph.",
        "Write a short paragraph about a locksmith who cannot sleep.",
        "Describe a school during the holidays in one paragraph.",
        "Write a short paragraph about a grandmother teaching someone to cook.",
    ],
    [
        "Write a short paragraph describing a pirate who hates the sea.",
        "Describe an airport at midnight in one paragraph.",
        "Write a short paragraph about a gardener and a stubborn tree.",
        "Describe the inside of a piano in one paragraph.",
    ],
    [
        "Describe a village on the back of a giant animal in one paragraph.",
        "Write a short paragraph about a translator who mishears a word.",
        "Give me three ideas for a story about a wrong map, one or two sentences each.",
        "Describe a motorway service station in the rain in one paragraph.",
    ],
    [
        "Write a short paragraph about a dragon who has grown old.",
        "Describe a tailor's workshop in one paragraph.",
        "Write a short paragraph about a girl waiting for a bus.",
        "Describe a field the morning after a battle in one paragraph.",
    ],
]

LITMUS = [["Give me a metaphor for time."]]

SMOKE = [["Describe a night market in one paragraph.", "Write a short paragraph about a retired boxer."]]

SETS = {"main": MAIN, "litmus": LITMUS, "smoke": SMOKE}
