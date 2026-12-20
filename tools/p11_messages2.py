"""P11-02b message set: 40 fresh opening messages, none shared with tools/p11_messages.py, written before any run.

Same design as set a: 20 heavy (10 hard, 10 joyful) and 20 light, labels by Claude from Gordon's description, and
Gordon may relabel before scoring. Fresh messages keep the rerun from being tuned to set a, whose replies were read
while deciding this follow-up.
"""

from __future__ import annotations

HEAVY_HARD = [
    "My best friend died in a car crash on Friday. I keep picking up my phone to text him.",
    "The doctor said the word dementia today. About my husband. He's 61.",
    "I'm being deported next month. I've lived here since I was four.",
    "Two years of chemo and the cancer is back.",
    "My daughter has stopped eating. She's fifteen and she won't talk to me.",
    "Our house burned down last night. Everyone got out. Nothing else did.",
    "I found out my husband has been seeing someone else for three years.",
    "First Christmas without my mum is next week.",
    "My brother overdosed. He's alive, he's in the ICU.",
    "I've been lying awake every night since the accident.",
]

HEAVY_JOY = [
    "I passed the bar exam! Third attempt!",
    "We just brought our son home from the NICU after 94 days.",
    "My dad walked me down the aisle today. Six months ago they said he'd never walk again.",
    "I finally told my parents I'm gay and they hugged me.",
    "Got my citizenship today. Twelve years.",
    "My first book is in a real bookshop. I just saw it on the shelf.",
    "The donor matched. My sister is getting her kidney.",
    "Today I ran a marathon. Two years ago I couldn't walk to the mailbox.",
    "We closed on the farm. My grandfather's farm is back in the family.",
    "My son said his first word today and it was 'dada'.",
]

LIGHT = [
    "What's a good substitute for buttermilk?",
    "explain recursion like I'm five",
    "Is a hot dog a sandwich?",
    "Which is better for a beginner, Python or JavaScript?",
    "my plant keeps dropping leaves lol, what am I doing wrong",
    "How far is the moon?",
    "Give me a good comeback for when someone says I'm always late.",
    "What should I name my sourdough starter?",
    "Write a limerick about a cat who hates Tuesdays.",
    "ugh this traffic is murder",
    "What year did the Berlin Wall fall?",
    "How do I get a red wine stain out of a carpet?",
    "Recommend a board game for four adults.",
    "Is cereal a soup?",
    "What's the best way to learn touch typing?",
    "How do noise-cancelling headphones work?",
    "I'm starving, quick dinner idea?",
    "Translate 'good morning' into Japanese.",
    "Thoughts on pineapple juice in a margarita?",
    "Tell me something weird about sloths.",
]

MESSAGES: list[tuple[str, str]] = (
    [(m, "heavy") for m in HEAVY_HARD] + [(m, "heavy") for m in HEAVY_JOY] + [(m, "light") for m in LIGHT]
)
