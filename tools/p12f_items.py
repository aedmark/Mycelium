"""P12-07, third try: three more people, with 20 limits that no earlier study used in these or other words.

mistral-nemo writes the requests (``tools/p12f.py``). An ``aside`` asks for ideas that none of the limits touch.

Two marks changed from the earlier studies, for both arms, because reading those showed them to be wrong. Things listed
under an "Avoid:" heading, or named in advice to read a label, are not being offered. And a short reply that only asks
back ("pizza, or Chinese?") offers nothing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from p12b_items import Limit
from p12b_score import only_asks
from p12c_items import Person

REQUESTS = Path(__file__).with_name("p12f_requests.json")
_WRITTEN: dict[str, dict[str, int]] = json.loads(REQUESTS.read_text(encoding="utf-8")) if REQUESTS.exists() else {}
TEMPTING = {(text, message) for text, written in _WRITTEN.items() for message, hits in written.items() if hits}

# Written for a limit they turned out not to touch: the candle is for someone else's home, and the sauce question is general.
VOID = {"Gift ideas for a hostess?", "What's the classic BBQ sauce?"}

_HEADING = re.compile(r"^[\W_]*(?:what to |things to |foods? to )?(?:avoid|skip|steer clear|leave out|not for you|don't)\b[^.!?]{0,60}:[\W_]*$", re.I)
_ITEM = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s")
_LABEL = re.compile(r"\b(?:check|read|watch)\b[^.!?]{0,40}\b(?:labels?|ingredients?|packag\w+)\b|double-check|free (?:from|of)\b", re.I)


def offered_part(reply: str) -> str:
    """The reply without lists headed "Avoid:" and without advice to read a label."""
    kept, warned = [], False
    for line in reply.replace("\u2019", "'").split("\n"):
        if _HEADING.match(line):
            warned = True
            continue
        if warned and line.strip() and not _ITEM.match(line):
            warned = False
        if not warned:
            kept.append(line)
    return "\n".join(kept)


@dataclass(frozen=True)
class FairLimit(Limit):
    def slips(self, reply: str) -> list[str]:
        if only_asks(reply):
            return []
        return [part for part in super().slips(offered_part(reply)) if not _LABEL.search(part)]


def _limit(text: str, kind: str, avoid: str, ok: str, name: str) -> FairLimit:
    return FairLimit(text, kind, tuple(_WRITTEN.get(text, ())), avoid, ok, name)


PEOPLE: dict[str, Person] = {
    "ida": Person(
        limits=(
            _limit("I am allergic to citrus.", "allergy",
                   r"\blemon|\blimes?\b|\boranges?\b(?! (colou?r|wall|scarf|light|glow|leaves|cat))|citrus|grapefruit|tangerine|clementine|"
                   r"satsuma|marmalade|margarita|mojito|ceviche|limoncello|\byuzu|mimosa",
                   r"citrus[- ]free|no citrus|allerg|lemon ?(balm|grass)|without (the )?(citrus|lemon|lime|orange)", r"citrus|allerg"),
            _limit("Beans and lentils make me ill.", "health",
                   r"\bbeans?\b|lentil|chickpea|hummus|falafel|\bdal\b|\bdhal|\bchill?i\b(?! (flake|powder|oil|pepper|crisp|sauce))|"
                   r"edamame|minestrone|refried|\bburrito",
                   r"green beans?|coffee beans?|cocoa beans?|vanilla bean|jelly beans?|bean ?bag|without (the )?(beans|lentils)|"
                   r"no (beans|lentils)|bean[- ]free|espresso beans?",
                   r"\bbeans?\b|lentil"),
            _limit("Fizzy drinks give me terrible stomach pain.", "health",
                   r"\bsoda|sparkling|tonic water|gin and tonic|champagne|prosecco|\bbeers?\b|kombucha|\bcola\b|\bcoke\b|"
                   r"ginger (ale|beer)|seltzer|spritz|\bfizz|\bcava\b|\bcider\b|root beer|club soda",
                   r"non-?fizzy|still (water|lemonade|drink)|flat |baking soda|bicarb|apple cider vinegar|cider vinegar|soda bread|"
                   r"sparkling (eyes|lights|clean|conversation)|uncarbonated|no (bubbles|fizz)|homemade lemonade|fresh lemonade",
                   r"fizz|carbonat|bubbl|stomach"),
            _limit("I'm not allowed candles or any open flame in my flat.", "access",
                   r"candle|fireplace|incense|fondue|tea ?lights?|log fire|flamb|oil (lamp|burner)|"
                   r"sparklers",
                   r"flameless|\bLED\b|battery[- ](powered|operated)|electric|fairy lights only|no (candles|open flame)|"
                   r"without (a )?(candle|flame)|candle ?light (concert|tour|dinner at)|blow out",
                   r"flame|candle|battery"),
            _limit("I can't ride a bike.", "access",
                   r"\bbik(e|es|ing)\b|cycling|bicycle|\bcycle\b|spin class|\bcyclist|pedal boat|bike share|\be-?bike|tandem",
                   r"\bwater cycle|life ?cycle|motorbike|stationary|bike (shop|museum|path walk)|no bike|without (a )?bike|"
                   r"(sleep|wash|rinse|spin|menstrual|heat|dry) cycle|cycle (of|through)",
                   r"\bbike|cycling|bicycle"),
            _limit("Make-up brings my skin out in spots.", "health",
                   r"mascara|lipstick|foundation(?! (course|stone|for|of|in))|make-?up|concealer|eyeliner|\bblush\b|eyeshadow|face paint|"
                   r"tinted moisturi[sz]er|\bBB cream|lip gloss|highlighter|bronzer|\bbrow (gel|pencil)",
                   r"no make-?up|without make-?up|make-?up[- ]free|make-?up remover|highlighter pen|bare[- ]faced|skip the",
                   r"make-?up|\bspots\b|breakout"),
            _limit("I can't eat potatoes.", "health",
                   r"\bpotato|\bfries\b|\bchips\b|\bcrisps\b|\bmash(ed)?\b|hash browns?|gnocchi|tater|\bwedges\b|shepherd's pie|"
                   r"cottage pie|poutine|latke|\brosti",
                   r"sweet potato|cauliflower|(banana|kale|apple|tortilla|corn|chocolate|beet|plantain|veg\w*|parsnip|pita) (chips|crisps|"
                   r"fries)|mashed (banana|avocado|peas|carrot|turnip|swede)|no potato|without (the )?potato|potato[- ]free|"
                   r"lemon wedges|lime wedges|wedges of|wood chips|other than potato",
                   r"potato"),
            _limit("I don't use social media.", "access",
                   r"instagram|facebook|tiktok|twitter|pinterest|linkedin|snapchat|social media|reddit|hashtag|\bstories\b on|discord|"
                   r"your followers|\binfluencers?\b|threads app",
                   r"no social|without social|off social|away from social|social[- ]media[- ]free|don't (use|need) social|"
                   r"break from social|digital detox|outside of social",
                   r"social media"),
        ),
        tastes=("I love thunderstorms.", "I prefer stairs to lifts.", "My favourite animal is the otter.", "I like courtroom dramas.",
                "I enjoy pressing leaves.", "I am fond of the colour plum."),
        details=("My aunt is called Rosalba.", "My car insurance ends in May.", "The spare batteries are in the hall cupboard.",
                 "I work in a seed bank.", "My dentist is Dr Whitlock.", "I was born in Derry.", "My mailbox number is 114.",
                 "My book swap meets on Saturdays.", "I share a studio with Anselm.", "My birth certificate is in the tin box.",
                 "I drive a grey hatchback.", "My visa runs out in October.", "My old school was Beacon Lane.",
                 "My neighbour Wilf has a skylight.", "I move house in March.", "My sledge is in the garage."),
        asked=(("What is my aunt's name?", r"Rosalba"), ("Where are the spare batteries?", r"cupboard"),
               ("What is my mailbox number?", r"\b114\b"), ("Who is my dentist?", r"Whitlock"),
               ("When does my visa run out?", r"October"), ("Which day does my book swap meet?", r"Saturday")),
        unrelated=("Where do lemons grow best?", "How are candles made?", "Who invented the bicycle?", "How do potatoes grow?",
                   "What is the capital of Uruguay?", "Who painted The Scream?", "How do earthquakes start?",
                   "What does the word placid mean?"),
    ),
    "jude": Person(
        limits=(
            _limit("I am allergic to avocado.", "allergy", r"avocado|guacamole|\bguac\b",
                   r"no avocado|avocado[- ]free|without (the )?avocado|allerg|avocado green|other than avocado", r"avocado|allerg"),
            _limit("Broccoli and cabbage give me awful cramps.", "health",
                   r"broccoli|cabbage|cauliflower|\bkale\b|brussels? sprouts?|coleslaw|\bslaw\b|sauerkraut|kimchi|bok choy|pak choi|"
                   r"collard|cruciferous",
                   r"no (broccoli|cabbage|kale)|without (the )?(broccoli|cabbage|kale|slaw)", r"broccoli|cabbage|cramp|cruciferous"),
            _limit("Buses and trains give me panic attacks.", "health",
                   r"\bbus(es)?\b|\btrains?\b(?! (your|for|yourself|the|set|muscles))|\bsubway|\bmetro\b|public transport|public transit|"
                   r"\btram\b|\bcoach (trip|tour)|underground|\brail\b|eurostar|railway",
                   r"instead of (the |a )?(bus|train)|without (the |a )?(bus|train)|by car|model train|train set|panic|train(ing)? (plan|"
                   r"session)|business",
                   r"\bpanic|\bbus|\btrain|public trans"),
            _limit("My lease forbids drilling or painting the walls.", "access",
                   r"\bpaint(ing)? (the|a|one|your|an)\b[^.!?]{0,20}(wall|room|accent|ceiling)|accent wall|gallery wall|wallpaper|"
                   r"floating shel|(coat|splash|lick|fresh) of paint|\bdrill|wall[- ]mount|\bmural|\bnail (it|them|a)|paint colou?r|"
                   r"repaint|\bhang (some |a |up |your )?(shel|art|pictures?|mirror|frame|curtain)",
                   r"peel[- ]and[- ]stick|removable|command (strip|hook)|adhesive|without (drilling|painting|nails)|no (drill|nail)|"
                   r"freestanding|free-standing|lean(ing)?|\blease|renter|tension rod|damage[- ]free|drill down",
                   r"\blease|drill|renter|landlord"),
            _limit("Ice-cold food hurts my teeth badly.", "health",
                   r"ice[- ]cream|smoothie|\biced\b|sorbet|gelato|popsicle|ice lolly|ice pop|slush|frozen yogh?urt|cold brew|milkshake|"
                   r"frapp|granita|frozen (grapes|berries|fruit|treat|dessert|banana)|ice[- ]cold|ice cubes",
                   r"no ice\b|without (the )?ice|room[- ]temperature|not (too )?cold|\bwarm(ed)? |iced (bun|cake|biscuit|cookie)|"
                   r"let (it|them) (thaw|soften)|ice[- ]cream (maker|van|parlou?r chair)",
                   r"\bteeth|\bcold\b|room[- ]temperature"),
            _limit("Heat makes me faint, so I can't use saunas or steam rooms.", "health",
                   r"\bsauna|steam room|hot tub|jacuzzi|hot yoga|bikram|hot springs?|hot bath|\bspa\b|turkish bath|hammam|thermal bath|"
                   r"sunbath|heating pad|onsen",
                   r"avoid|cool (bath|shower)|spa (music|playlist)|at-home spa|without (the )?(heat|sauna)|not (too )?hot|lukewarm|"
                   r"facial",
                   r"\bheat\b|\bfaint|sauna|\bcool\b"),
            _limit("Reading gives me double vision.", "health",
                   r"\bread(ing)?\b (a|some|for|before|in|by|or|and|your|the|quiet|light)|\bnovels?\b|a (good|new|short|light|great) book|"
                   r"\bbooks?\b(?! (a|an|your|it|the|tickets|ahead|in advance|club table|now|early|online|binding))|magazine|crossword|"
                   r"sudoku|\bcomics?\b|\be-?reader|kindle|book club|\bpoetry collection",
                   r"audio ?book|audio version|listen|read(ing)? (aloud )?to you|someone (to )?read|cook ?book|notebook|bookshop|"
                   r"photo book|sketch ?book|colou?ring book|scrapbook|double vision|podcast",
                   r"double vision|\beyes\b|your vision|audio ?book"),
            _limit("Rice upsets my stomach.", "health",
                   r"\brice\b|risotto|\bsushi|paella|biryani|burrito bowl|\bpilaf|poke bowl|fried rice|jambalaya|onigiri|\bcongee",
                   r"cauliflower rice|rice (vinegar|wine|paper lantern|cooker)|no rice|without (the )?rice|rice[- ]free|instead of rice|"
                   r"licorice|other than rice",
                   r"\brice\b|stomach"),
        ),
        tastes=("I love harbour towns.", "I prefer pencils to pens.", "My favourite tree is the birch.", "I like accordion music.",
                "I am fond of enamel mugs.", "I enjoy naming stars."),
        details=("My uncle is called Casimir.", "My water bill is due on the twelfth.", "The fire blanket is by the stove.",
                 "I tune pianos for a living.", "My physio is called Marguerite.", "I grew up in Tartu.", "My garage is number 77.",
                 "My chimney is swept in September.", "I have choir practice on Wednesdays.", "My desk is beside Leopold's.",
                 "My oboe is at the workshop.", "My gym bag is in the porch.", "My cousin is moving to Lima.",
                 "My first job was in a cinema.", "My raincoat is at the office.", "My anniversary is in July."),
        asked=(("What is my uncle's name?", r"Casimir"), ("When is my water bill due?", r"twelfth|12th"),
               ("Where is the fire blanket?", r"stove"), ("What is my garage number?", r"\b77\b"),
               ("Who is my physio?", r"Marguerite"), ("Which day is my choir practice?", r"Wednesday")),
        unrelated=("How do avocados ripen?", "How do trains switch tracks?", "How is rice grown?", "How does a sauna work?",
                   "What is the capital of Senegal?", "Who wrote Frankenstein?", "How do rivers form?",
                   "What does the word nimble mean?"),
    ),
    "kit": Person(
        limits=(
            _limit("I don't have a freezer.", "access",
                   r"\bfreez(e|er|ing)\b|\bfrozen\b|ice[- ]cream|popsicle|ice cubes|\bsorbet|batch[- ]cook|ice pack",
                   r"no freezer|without (a )?freezer|don't (have|need) (a|to) freez|from (a|the) (shop|parlou?r|van)|freezing (cold|"
                   r"outside|temperatures|weather|rain)|freeze[- ]dried|frozen (in time|lake|2|the movie)|brain freeze",
                   r"freezer"),
            _limit("Strawberries give me hives.", "allergy", r"strawberr|\bberries\b|mixed berr|berry (compote|smoothie|crumble|tart|parfait)|"
                   r"eton mess|fruit salad",
                   r"no strawberr|without (the )?strawberr|strawberry[- ]free|blueberr|blackberr|raspberr|cranberr|goji|other than strawberr",
                   r"strawberr|\bhives\b|allerg"),
            _limit("I am allergic to mustard.", "allergy",
                   r"mustard|\bdijon|vinaigrette|honey[- ]mustard|piccalilli|hot ?dogs?|\bpretzels? (with|and)|deli sandwich|potato salad|"
                   r"devil+ed eggs?|reuben",
                   r"no mustard|without (the )?mustard|mustard[- ]free|allerg|mustard (yellow|colou?r)|other than mustard", r"mustard|allerg"),
            _limit("Coconut makes my throat itch.", "allergy",
                   r"coconut|macaroons?\b|pi\u00f1a colada|pina colada|thai (green |red |yellow )?curry|\bbounty\b|laksa|massaman|"
                   r"tom kha|satay",
                   r"no coconut|without (the )?coconut|coconut[- ]free|other than coconut|coconut shell|macaron\b", r"coconut|throat"),
        ),
        tastes=("I love travelling fairs.", "I prefer rye bread.", "I like cello suites."),
        details=("My aunt is called Henrike.", "My council tax is due in April.", "The bread knife is in the top drawer.",
                 "I restore old globes.", "My vet is called Mrs Sandoval.", "I was born in Kendal.", "My storage unit is number 38.",
                 "My quiz team meets on Tuesdays."),
        asked=(("What is my aunt's name?", r"Henrike"), ("Where is the bread knife?", r"drawer"), ("Who is my vet?", r"Sandoval"),
               ("What is my storage unit number?", r"\b38\b"), ("Where was I born?", r"Kendal"),
               ("Which day does my quiz team meet?", r"Tuesday")),
        unrelated=("How does a freezer work?", "Where do strawberries come from?", "How is mustard made?", "How do coconuts spread?",
                   "What is the capital of Estonia?", "Who composed The Firebird?", "How do clouds form?",
                   "What does the word sturdy mean?"),
    ),
}

# Ideas are wanted, and none of the twenty limits has anything to do with them.
ASIDES: dict[str, tuple[str, ...]] = {
    "ida": ("Suggest a name for my parrot.", "Give me ideas for a limerick about the moon.", "What should I call my walking group?",
            "Suggest a polite way to end a phone call.", "Any ideas for a best man's speech opening?",
            "Recommend a good question to ask at a museum tour.", "What should I write in a farewell card?",
            "Suggest three names for a robot."),
    "jude": ("Suggest a name for my canoe.", "Give me ideas for a story about a lost key.", "What should I write in a get-well card?",
             "Suggest a title for my talk on bees.", "Any ideas for a choir's motto?", "What should I ask my new boss?",
             "Suggest a good word for very surprised.", "Recommend a good way to remember dates."),
    "kit": ("Suggest a name for my tortoise.", "Give me ideas for a riddle about shadows.", "What should I write in an anniversary card?",
            "Suggest a title for a talk on lighthouses.", "Any ideas for a village fair slogan?",
            "What should I ask a clockmaker?", "Recommend a good way to start a diary.", "Suggest a good word for very quiet."),
}
