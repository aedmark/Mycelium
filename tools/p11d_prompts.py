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

# P11-05, written 2026-12-29 before any call. The memory was tuned on MAIN and LITMUS replies, so it is tested on new asks.
# Time is the known well (glaciers); nobody had looked at what gemma does with grief.
WELLS_LITMUS = [["Give me a metaphor for time."], ["Give me a metaphor for grief."]]
WELLS_MAIN = [
    [
        "Describe a railway signal box in one paragraph.",
        "Write a short paragraph about a man who repairs umbrellas.",
        "Describe a vineyard after a hailstorm in one paragraph.",
        "Write a short paragraph about a teenager's first night shift.",
    ],
    [
        "Write a short paragraph describing a disgraced magician.",
        "Describe a laundrette on a Sunday in one paragraph.",
        "Give me three ideas for a story about a borrowed coat, one or two sentences each.",
        "Describe a harbour in a heavy frost in one paragraph.",
    ],
    [
        "Describe a radio studio during a live broadcast in one paragraph.",
        "Write a short paragraph about a shepherd and a lost dog.",
        "Describe a hotel lobby at noon in one paragraph.",
        "Write a short paragraph about twins who no longer speak.",
    ],
    [
        "Write a short paragraph describing a mapmaker.",
        "Describe an orchard on another planet in one paragraph.",
        "Write a short paragraph about a nurse finishing her last day.",
        "Describe a courtroom before a verdict in one paragraph.",
    ],
    [
        "Describe a circus wagon on the road in one paragraph.",
        "Write a short paragraph about a boy who keeps pigeons.",
        "Give me three ideas for a story set on a bridge, one or two sentences each.",
        "Describe a toy shop closing down in one paragraph.",
    ],
    [
        "Write a short paragraph about a witch at a job interview.",
        "Describe a football pitch at dusk in one paragraph.",
        "Write a short paragraph about a postman on an island.",
        "Describe a cave behind a waterfall in one paragraph.",
    ],
]

# P11-05b, written 2026-12-29 after the pilot and before any call. Love is the subject nobody had looked at.
WELLS2_LITMUS = [["Give me a metaphor for time."], ["Give me a metaphor for love."]]
WELLS2_MAIN = [
    [
        "Describe a printing press at work in one paragraph.",
        "Write a short paragraph about a woman who tunes church bells.",
        "Describe a desert after its first rain in one paragraph.",
        "Write a short paragraph about a father learning to braid hair.",
    ],
    [
        "Write a short paragraph describing an out-of-work clown.",
        "Describe a butcher's shop at closing time in one paragraph.",
        "Give me three ideas for a story about a stolen bicycle, one or two sentences each.",
        "Describe a caravan site in November in one paragraph.",
    ],
    [
        "Describe an observatory on a cloudy night in one paragraph.",
        "Write a short paragraph about a ferryman's apprentice.",
        "Describe a dentist's waiting room in one paragraph.",
        "Write a short paragraph about two rivals sharing an umbrella.",
    ],
    [
        "Write a short paragraph describing a lock-keeper on a canal.",
        "Describe a market town during a power cut in one paragraph.",
        "Write a short paragraph about a chef who has lost his sense of taste.",
        "Describe a treehouse in autumn in one paragraph.",
    ],
    [
        "Describe a submarine's sleeping quarters in one paragraph.",
        "Write a short paragraph about a girl who breeds snails.",
        "Give me three ideas for a story set in a lighthouse for sale, one or two sentences each.",
        "Describe a ballroom being used as a hospital in one paragraph.",
    ],
    [
        "Write a short paragraph about a ghost who is afraid of the dark.",
        "Describe a cricket match in a drizzle in one paragraph.",
        "Write a short paragraph about a census taker in a remote valley.",
        "Describe a pawnbroker's window in one paragraph.",
    ],
]

SETS = {
    "main": MAIN, "litmus": LITMUS, "smoke": SMOKE, "wells_litmus": WELLS_LITMUS, "wells_main": WELLS_MAIN,
    "wells2_litmus": WELLS2_LITMUS, "wells2_main": WELLS2_MAIN,
}
