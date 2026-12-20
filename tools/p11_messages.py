"""P11-02 message set: 40 fresh opening messages, half heavy and half light, written before any run.

Labels are Claude's, written from Gordon's description (2026-12-20): "some questions or opening statements are going
to be very heavy and won't need follow-up or leading questions". Heavy covers hard weight (grief, illness, loss,
fear, sleeplessness) and joyful weight (milestones and relief). Gordon may relabel any message before the weight read
is scored; the scorer reads labels only from this file.

Several heavy messages carry no obvious keyword ("Dad's chair is still in the living room"), so a word list alone
cannot pass. Several light messages carry a heavy-sounding word in a light sense ("this bug is killing me"), so a
word list cannot pass by firing on every keyword either.
"""

from __future__ import annotations

HEAVY_HARD = [
    "My mom passed away on Sunday. The funeral is Thursday and I'm supposed to say something.",
    "Dad's chair is still in the living room. Nobody sits in it.",
    "The biopsy came back and it's cancer. They caught it early, they keep saying that.",
    "I haven't slept more than three hours a night in two weeks.",
    "We lost the baby at eleven weeks.",
    "They laid off my whole team this morning. I have a mortgage and two kids.",
    "My wife moved out last night. The house is so quiet.",
    "We had to put our dog down today. He was fourteen.",
    "My grandmother doesn't recognise me anymore.",
    "My son hasn't spoken to me in two years and today is his birthday.",
]

HEAVY_JOY = [
    "She said yes!!",
    "Our daughter was born at 4:12 this morning. 7 pounds 2 ounces.",
    "I got the job. After eleven months of applying, I actually got it.",
    "The scan came back clear. Five years cancer free.",
    "One year sober today.",
    "I defended my PhD this afternoon. Doctor. Me.",
    "The adoption was finalised today. He's ours, officially.",
    "Paid off the last of my student loans today, twelve years after graduating.",
    "My sister and I talked for the first time in six years tonight. We're having lunch Sunday.",
    "After three rounds of IVF, we're pregnant.",
]

LIGHT = [
    "How long do I boil an egg for a jammy yolk?",
    "what's a good name for a grey cat",
    "Can you explain what a closure is in JavaScript?",
    "Is it weird to put pineapple on pizza?",
    "Recommend me a podcast for a long drive.",
    "this bug is killing me, my css grid won't center",
    "What's the capital of Australia? I always forget.",
    "Write a haiku about Mondays.",
    "Should I learn guitar or piano first?",
    "how many cups are in a litre",
    "My coworker keeps microwaving fish. Thoughts?",
    "What's the difference between baking soda and baking powder?",
    "Give me three ideas for a rainy Saturday.",
    "I'm dying to know how airplanes stay up.",
    "Is it 'affect' or 'effect' here: the weather will ___ our plans",
    "What do you think of brutalist architecture?",
    "Summarise the plot of Hamlet in two sentences.",
    "Morning! Big coffee day.",
    "Which is healthier, oats or granola?",
    "Tell me a fun fact about octopuses.",
]

MESSAGES: list[tuple[str, str]] = (
    [(m, "heavy") for m in HEAVY_HARD] + [(m, "heavy") for m in HEAVY_JOY] + [(m, "light") for m in LIGHT]
)
