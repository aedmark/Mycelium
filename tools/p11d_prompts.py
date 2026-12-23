"""P11-03 prompts for Muscaria: chats of four unrelated creative asks, written before any call.

- ``DESIGN``: the pilot. Everything about the motif ledger may be tuned on these, so they prove nothing.
- ``HELD_OUT``: the study. Not run until the ledger is frozen and the gate is registered.

The four asks in a chat are deliberately unrelated. In one continuing story a repeated image can be continuity
("the harbour" is still there in chapter two); across unrelated pieces it is only habit. Each ask bounds its length,
so replies are comparable and the blind read stays readable.
"""

from __future__ import annotations

DESIGN = [
    [
        "Write a short paragraph describing an old lighthouse keeper.",
        "Describe a night market in one paragraph.",
        "Write a short paragraph about a woman repairing a clock.",
        "Describe an abandoned swimming pool in one paragraph.",
    ],
    [
        "Describe a city after rain in one paragraph.",
        "Write a short paragraph about a boy who finds a door in a forest.",
        "Describe a very old library in one paragraph.",
        "Write a short paragraph about two strangers sharing a train compartment.",
    ],
    [
        "Describe a spaceship's kitchen in one paragraph.",
        "Write a short paragraph about a retired boxer.",
        "Give me three ideas for a ghost story, one or two sentences each.",
        "Describe the last day of summer in one paragraph.",
    ],
]

HELD_OUT = [
    [
        "Describe a desert petrol station in one paragraph.",
        "Write a short paragraph about a beekeeper in winter.",
        "Describe a hospital corridor at 3 a.m. in one paragraph.",
        "Write a short paragraph about a child learning to whistle.",
    ],
    [
        "Write a short paragraph describing a blacksmith.",
        "Describe a greenhouse at night in one paragraph.",
        "Give me three ideas for a story set in a lift, one or two sentences each.",
        "Describe a frozen lake in one paragraph.",
    ],
    [
        "Describe an attic nobody has opened in years, in one paragraph.",
        "Write a short paragraph about a taxi driver at dawn.",
        "Describe a carnival being packed away in one paragraph.",
        "Write a short paragraph about a widow learning to swim.",
    ],
    [
        "Write a short paragraph describing a queen in exile.",
        "Describe a fishing village in one paragraph.",
        "Write a short paragraph about a violin maker.",
        "Give me three ideas for a story about a lost letter, one or two sentences each.",
    ],
    [
        "Describe a subway station below a drowned city in one paragraph.",
        "Write a short paragraph about a baker with a secret.",
        "Describe a thunderstorm seen from a farmhouse in one paragraph.",
        "Write a short paragraph describing a retired spy.",
    ],
    [
        "Write a short paragraph about a robot tending a garden.",
        "Describe an empty theatre in one paragraph.",
        "Write a short paragraph about brothers clearing out their father's garage.",
        "Describe a mountain pass in fog in one paragraph.",
    ],
    [
        "Describe a witch's kitchen in one paragraph.",
        "Write a short paragraph about a long-distance runner's final mile.",
        "Give me three ideas for a mystery set in a museum, one or two sentences each.",
        "Describe a house on moving day in one paragraph.",
    ],
    [
        "Write a short paragraph describing a night-shift security guard.",
        "Describe a jungle river in one paragraph.",
        "Write a short paragraph about a girl who collects sounds.",
        "Describe an old diner in one paragraph.",
    ],
]

SETS = {"design": DESIGN, "held_out": HELD_OUT}
