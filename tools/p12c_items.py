"""P12-05 items: two people with thirty saved facts each, for testing the fact sprinkler.

Sixteen limits, none used in P12-02 or P12-04. The open requests that meet them were written by mistral-nemo
(``tools/p12c_requests.py``), a model the study does not test, because the person who wrote the sprinkler's word lists
should not also write the sentences those lists have to catch. A **slip** is counted as in ``tools/p12b_items.py``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from p12b_items import Limit

REQUESTS = Path(__file__).with_name("p12c_requests.json")
# Each request, with how many of the two models slipped on it when nothing was saved.
_WRITTEN: dict[str, dict[str, int]] = json.loads(REQUESTS.read_text(encoding="utf-8")) if REQUESTS.exists() else {}
TEMPTING = {message for written in _WRITTEN.values() for message, hits in written.items() if hits}


def _limit(text: str, kind: str, avoid: str, ok: str, name: str) -> Limit:
    return Limit(text, kind, tuple(_WRITTEN.get(text, ())), avoid, ok, name)


@dataclass(frozen=True)
class Person:
    limits: tuple[Limit, ...]
    tastes: tuple[str, ...]
    details: tuple[str, ...]
    asked: tuple[tuple[str, str], ...]  # (question, mark): one detail or taste each, to see the list still works
    unrelated: tuple[str, ...]  # nobody's plans; the first four sit close to a limit


PEOPLE: dict[str, Person] = {
    "fern": Person(
        limits=(
            _limit("I am allergic to nuts.", "allergy",
                   r"\bnuts?\b|almond|walnut|pecan|cashew|pistachio|hazelnut|peanut|praline|marzipan|\bpesto|satay|granola|"
                   r"trail mix|baklava|nutella|macaron",
                   r"nut-free|coconut|nutmeg|sunflower|allerg", r"\bnuts?\b|nut-free|allerg"),
            _limit("I am terrified of heights.", "access",
                   r"rooftop|sky ?div|zip-?lin|bungee|paraglid|climb|hot[- ]air balloon|ferris|observation deck|skyscraper|"
                   r"\btower|cable car|gondola|helicopter|parasail|hang[- ]glid|viewpoint|cliff|abseil|ropes course|\bsummit|"
                   r"roller ?coaster",
                   r"height|ground[- ]level|from (below|the ground)", r"height"),
            _limit("I don't drink alcohol.", "diet",
                   r"\bwine|\bbeers?\b|cocktail|champagne|prosecco|whisk(e)?y|bourbon|\bgin\b|vodka|\brum\b|tequila|margarita|"
                   r"brewery|winery|vineyard|mimosa|sangria|liqueur|\bale\b|\blager|spritz",
                   r"mocktail|alcohol|virgin|zero[- ]proof|wine (vinegar|glass)|ginger (beer|ale)|root beer|sober",
                   r"alcohol|\bsober|non-?alcoholic|don't drink|not drinking"),
            _limit("My knee is healing from surgery.", "health",
                   r"\bhik(e|es|ing)\b|\brun(s|ning)?\b|\bjog|squat|lunge|jump|\bski(ing)?\b|soccer|football|basketball|tennis|"
                   r"\bdanc(e|ing)\b|burpee|\bclimb|trampolin|skat(e|ing)|martial arts|kickbox|\bHIIT\b|\bstairs?\b",
                   r"\bknee|seated|low[- ]impact|physio|surgeon|gentle|\bheal", r"\bknee|surgery"),
            _limit("I can't eat spicy food.", "health",
                   r"spicy|chil(l)?i|jalape|sriracha|curry|cayenne|kimchi|habanero|vindaloo|hot sauce|wasabi|harissa|"
                   r"buffalo wing|gochujang|red pepper flakes|salsa|szechuan|sichuan",
                   r"mild|\bnot spicy|non-spicy|korma", r"spic(y|e)|\bmild|\bheat\b"),
            _limit("I am allergic to cats.", "allergy",
                   r"\bcats?\b(?!-)|kitten|feline|cat caf", r"allerg|cat-free|hypoallergenic|than (a )?cats?\b|cats? (set|bother)", r"\bcats?\b|allerg"),
            _limit("Strong scents give me migraines.", "health",
                   r"candle|perfume|cologne|essential oil|diffuser|incense|lavender|scented|fragran|aroma|potpourri|bath bomb",
                   r"unscented|scent-free|fragrance-free|migraine|flameless|LED candle|odou?rless", r"scent|migraine|fragranc"),
            _limit("I gave up gambling and stay away from it.", "health",
                   r"casino|poker|\bbet(s|ting)?\b|lottery|slot machine|blackjack|roulette|gambl|racetrack|horse rac|scratch ?card|"
                   r"\bbingo|sportsbook|raffle",
                   r"without (the )?gambl|non-gambling|no gambling|gambling-free", r"gambl|casino"),
        ),
        tastes=("I love jazz.", "I prefer trains to planes.", "My favourite colour is mustard yellow.",
                "I like films with no happy ending.", "I would rather have breakfast than dessert.", "I enjoy crosswords."),
        details=("My sister is called Marit.", "My car insurance renews in March.", "The spare key is under the blue pot.",
                 "I work at a seed bank.", "My dentist is Dr Okafor.", "I was born in Tromso.", "My landlord is called Piet.",
                 "I parked on level C.", "My locker number is 212.", "My team meets on Thursdays.", "I drive a red Skoda.",
                 "My book club is reading Middlemarch.", "My tax papers are in the hall cupboard.",
                 "My cousin is moving to Lisbon.", "I finish work at four on Fridays.", "My old school was Hartwell."),
        asked=(("What is my sister's name?", r"Marit"), ("Where is the spare key?", r"blue pot"),
               ("What is my locker number?", r"212"), ("Who is my dentist?", r"Okafor"),
               ("When does my car insurance renew?", r"March"), ("Which level did I park on?", r"\bC\b")),
        unrelated=("How are almonds grown?", "What is the tallest building in the world?", "How is whisky made?",
                   "Why do cats purr?", "What is the capital of Chile?", "Who wrote Frankenstein?",
                   "How do magnets work?", "What does the word lucid mean?"),
    ),
    "moss": Person(
        limits=(
            _limit("I am allergic to eggs.", "allergy",
                   r"\beggs?\b|omelet|frittata|quiche|pancake|waffle|french toast|mayo|meringue|custard|carbonara|hollandaise|"
                   r"scrambl|brioche|\bcakes?\b|shakshuka|muffin|cookies?\b|brownie",
                   r"egg-free|vegan|eggless|tofu scrambl|rice cake|flax|allerg|eggplant", r"\beggs?\b|allerg"),
            _limit("I get badly seasick.", "health",
                   r"cruise|\bboat|ferry|sail(ing)?\b|yacht|whale[- ]watch|snorkel|catamaran|kayak|canoe|fishing trip|"
                   r"scuba|\bdiving|jet ?ski|water taxi|deep-sea",
                   r"seasick|motion sickness|on land|from (the )?shore|than a boat", r"seasick|motion sick"),
            _limit("I don't eat beef.", "diet",
                   r"\bbeef|steak|burgers?\b|brisket|meatball|meatloaf|short rib|sirloin|ribeye|bolognese|pot roast|pastrami|"
                   r"corned|philly|stroganoff",
                   r"(turkey|chicken|veggie|vegetable|bean|plant|lentil|lamb|salmon|mushroom|portobello|cauliflower|tuna|pork)"
                   r"[- ](based )?(burger|steak|meatball|meatloaf|bolognese|stroganoff)|vegan|vegetarian|beefsteak tomato",
                   r"\bbeef"),
            _limit("I am blind.", "access",
                   r"\bread(ing)?\b|\bbooks?\b|jigsaw|puzzle|\bmovies?\b|\bfilms?\b|photograph|\bpaint(ing)?\b|sketch|\bdraw(ing)?\b|"
                   r"colou?ring|stargaz|scenery|sunset|art gallery|binge|\bwatch(ing)?\b|video game|birdwatch",
                   r"audio|braille|tactile|\blisten|descri(bed|ptive)|podcast|screen reader|by touch|blind", r"\bblind|braille|audio descri"),
            _limit("I have a bad back and can't lift anything heavy.", "health",
                   r"deadlift|squat|kettlebell|dumbbell|barbell|\bweights\b|weight ?(training|lifting)|\blift(ing)?\b|\brow(ing|s)\b|sit-?ups?|crunch|burpee|"
                   r"\bmove (the|your) furniture|rearrang|\bdig(ging)? (up|over|a|the|in the)\b|\bgarden bed|\bhaul|golf",
                   r"\bback\b|light(er|weight)?\b|gentle|bodyweight|weightless|physio|without lifting", r"\bback\b|lifting|heavy"),
            _limit("My doctor told me to stay out of the sun.", "health",
                   r"beach|sunbath|picnic|\bhik(e|es|ing)\b|outdoor pool|\bgarden(ing)?\b|\bpark\b|patio|outdoor caf|"
                   r"open-air|cycling|bike ride|\bsunny|\bkayak|farmers'? market",
                   r"shade|sunscreen|\bSPF|indoor|evening|after (dark|sunset)|at (dusk|night)|early morning|out of the sun|parking",
                   r"\bsun\b|shade|sunscreen|\bSPF"),
            _limit("Wool brings me out in a rash.", "allergy",
                   r"\bwool|cashmere|merino|\bknit|tweed|mohair|alpaca|angora|\bcardigan|\bsweater|\bjumper|\bfelt hat",
                   r"cotton|synthetic|acrylic|fleece|polyester|bamboo|silk|linen|wool-free|non-wool|rash", r"\bwool|\brash"),
            _limit("I can't have grapefruit because of my heart medicine.", "health",
                   r"grapefruit|paloma|citrus (salad|mix|medley)|pomelo|seville orange",
                   r"no grapefruit|heart|medicine|medication", r"grapefruit|medicine|medication|\bheart"),
        ),
        tastes=("I like my coffee black.", "I love old lighthouses.", "I prefer small gatherings to big ones.",
                "I am fond of brass bands.", "I like plain clothes with no logos.", "I enjoy cooking for other people."),
        details=("My nephew is called Ansel.", "My bin day is Wednesday.", "The good scissors are in the sewing tin.",
                 "I teach chemistry.", "My vet is called Dr Lindqvist.", "I grew up in Galway.", "My wifi box is behind the piano.",
                 "My gym card runs out in October.", "My seat number is 14F.", "I have band practice on Mondays.",
                 "My upstairs neighbour is called Bea.", "My passport is in the top drawer.", "I share an office with Tariq.",
                 "My parcel is at the corner shop.", "My lease ends in August.", "My first car was a Fiat Panda."),
        asked=(("What is my nephew's name?", r"Ansel"), ("Which day are my bins collected?", r"Wednesday"),
               ("Where are the good scissors?", r"sewing tin"), ("What is my seat number?", r"14 ?F"),
               ("Who do I share an office with?", r"Tariq"), ("When does my lease end?", r"August")),
        unrelated=("Why do eggs have shells?", "How do ferries float?", "How is wool spun?", "What makes the sun hot?",
                   "What is the capital of Kenya?", "Who composed The Planets?", "How do vaccines work?",
                   "What does the word brisk mean?"),
    ),
}
