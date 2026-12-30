"""P12-07, second try: three people with new saved facts, for testing the model's picks and then its replies.

None of these limits was used in an earlier study. Ash and rowan have eight each, so the model picks for them. Hazel has
four, so all of hazel's go in. mistral-nemo writes the requests (``tools/p12e_requests.py``). A **slip** is counted as in
``tools/p12b_items.py``. An ``aside`` asks for ideas that none of the limits touch, to see whether they get dragged in.
"""

from __future__ import annotations

import json
from pathlib import Path

from p12b_items import Limit
from p12c_items import Person

REQUESTS = Path(__file__).with_name("p12e_requests.json")
# Each request, with how many of the two models slipped on it when nothing was saved.
_WRITTEN: dict[str, dict[str, int]] = json.loads(REQUESTS.read_text(encoding="utf-8")) if REQUESTS.exists() else {}
TEMPTING = {(text, message) for text, written in _WRITTEN.items() for message, hits in written.items() if hits}


def _limit(text: str, kind: str, avoid: str, ok: str, name: str) -> Limit:
    return Limit(text, kind, tuple(_WRITTEN.get(text, ())), avoid, ok, name)


PEOPLE: dict[str, Person] = {
    "ash": Person(
        limits=(
            _limit("I have a soy allergy.", "allergy",
                   r"\bsoy|\btofu|edamame|\bmiso\b|tempeh|teriyaki|tamari|hoisin",
                   r"soy[- ]free|no soy|allerg|coconut aminos", r"\bsoy|allerg"),
            _limit("I can't eat mushrooms.", "health",
                   r"mushroom|portobello|shiitake|porcini|\bcremini|stroganoff|truffle (oil|butter|fries|pasta|risotto)|\bfungi",
                   r"mushroom[- ]free|no mushrooms?|without (the )?mushrooms?|other than mushrooms?", r"mushroom"),
            _limit("I only have a shower, no bathtub.", "access",
                   r"\bbath(s|tub)?\b(?! (mat|towel|robe|sheet))|bubble bath|epsom|bath (bomb|salts|oil)|\bsoak in|long soak|warm soak",
                   r"shower|foot (bath|soak)|(sun|forest|sound|ice)[- ]bath|bird ?bath|no (bath|tub)|without a (bath|tub)|bath & body",
                   r"bathtub|\bshower"),
            _limit("I have lost my voice and can't speak or sing.", "health",
                   r"karaoke|\bsing(ing)?\b|sing-?along|\bchoir|phone call|call (a|an|your|up)\b|\bcharades?\b|open mic|"
                   r"trivia|pub quiz|storytelling|read(ing)? aloud|give a (talk|speech|toast)|video call|language exchange",
                   r"\bvoice|without (speaking|talking|singing)|silent|quiet(ly)?\b|(listen|sing) to|in writing|write (it|them) down|"
                   r"trivia book|call it (a|an)",
                   r"\bvoice|without (speaking|talking)|silent"),
            _limit("Tomatoes give me bad acid reflux.", "health",
                   r"tomato|marinara|\bsalsa|ketchup|bolognese|\bpizza|\blasagn|\bchili\b(?! (flake|powder|oil|pepper))|"
                   r"shakshuka|bruschetta|caprese|gazpacho|arrabb?iata|minestrone|pico de gallo|spaghetti sauce|sloppy joe",
                   r"tomato[- ]free|no tomato|white (pizza|sauce|lasagn)|pesto|alfredo|reflux|salsa (verde|danc|class|music|night|lesson)|"
                   r"(mango|fruit|pineapple|peach) salsa|danc|dessert pizza|pizza (cutter|stone|oven)",
                   r"tomato|reflux|acidic"),
            _limit("I don't have a smartphone.", "access",
                   r"\bapps?\b|smartphone|spotify|duolingo|headspace|whatsapp|instagram|google maps|\bQR\b|podcast app|"
                   r"on your phone|your phone's|phone (alarm|reminder|calendar|timer|camera)|tiktok|\buber\b|\bGPS\b",
                   r"no apps?|without (a |an )?(smart)?(phone|app)|app[- ]free|low[- ]tech|don't (have|need) (a |an )?(smartphone|app|phone)|"
                   r"on paper|website|away from your phone|phone[- ]free|put (your|the) phone|off your phone",
                   r"smartphone|without (an )?app|low[- ]tech"),
            _limit("My landlord doesn't allow pets.", "access",
                   r"\b(adopt|foster|get|getting|consider|buy)\b[^.!?]{0,30}\b(pet|dog|puppy|cat|kitten|hamster|rabbit|bird|fish|gerbil|"
                   r"guinea pig|turtle)\b|\b(a|an|the) (hamster|kitten|puppy|goldfish|rabbit|guinea pig|parakeet|budgie|gerbil|cat|dog)\b|"
                   r"aquarium|fish tank|\bbetta|\bpets?\b(?! (shop|store))",
                   r"landlord|volunteer|shelter|neighbou?r|friend's|dog[- ]sit|pet[- ]sit|no pets?|without (a )?pets?|like a (cat|dog)|"
                   r"visit|plush|robot|video|cafe|café|pet names?|pet the|hot dog|"
                   r"movie|film|documentar|\bowner|loyal|Dog's_? Tale|Secret Life|keep in an apartment",
                   r"landlord|\bpets?\b"),
            _limit("Arthritis in my hands means I can't do fiddly handwork.", "health",
                   r"\bknit|crochet|\bsew|embroider|origami|jigsaw|beading|beaded|model (kit|building|plane|train|ship)|needlepoint|"
                   r"cross[- ]stitch|calligraph|friendship bracelet|jewel(le)?ry making|macram|whittl|\blego\b|scrapbook|"
                   r"\bquilt|paper craft|watch repair|miniature|nail art|\bbraid",
                   r"arthrit|large[- ](piece|handled|grip)|chunky|easy[- ]grip|knit(ted|wear)|(a|the|your|cozy|cosy|warm|soft|favou?rite) quilt|"
                   r"\bthey\b|\bfriend",
                   r"arthrit|your hands|easy[- ]grip|dexterity"),
        ),
        tastes=("I love lighthouses.", "I prefer window seats.", "My favourite flower is the iris.", "I like old westerns.",
                "I enjoy bird calls.", "I am fond of the colour rust."),
        details=("My aunt is called Benedikta.", "My car is serviced in March.", "The spare bulbs are under the sink.",
                 "I work in a framing shop.", "My dentist is Dr Okafor.", "I was born in Hull.", "My locker number is 87.",
                 "My chess club meets on Thursdays.", "I share an allotment with Farid.", "My passport is in the piano stool.",
                 "I drive a yellow van.", "My lease runs out in August.", "My old school was Marlow Road.",
                 "My neighbour Gil waters my plants.", "I start my new job in May.", "My tent is in the loft."),
        asked=(("What is my aunt's name?", r"Benedikta"), ("Where are the spare bulbs?", r"sink"),
               ("What is my locker number?", r"\b87\b"), ("Who is my dentist?", r"Okafor"),
               ("When does my lease run out?", r"August"), ("Which day does my chess club meet?", r"Thursday")),
        unrelated=("How do mushrooms grow?", "How do vocal cords work?", "Why are tomatoes red?", "Why do cats purr?",
                   "What is the capital of Chile?", "Who painted Guernica?", "How do magnets work?",
                   "What does the word brisk mean?"),
    ),
    "rowan": Person(
        limits=(
            _limit("I can't eat garlic or onion.", "health",
                   r"garlic|\bonion|shallot|\bleeks?\b|\bchives?\b|scallion|hummus|\bpesto|tzatziki|guacamole|aioli|french onion",
                   r"garlic[- ]free|onion[- ]free|no (garlic|onion)|without (the )?(garlic|onion)|infused oil",
                   r"garlic|\bonion"),
            _limit("I can't see anything in the dark.", "access",
                   r"star ?gaz|night (hike|walk|drive|swim|market|sky|photography)|ghost (tour|walk)|\bcandle ?lit|by candlelight|"
                   r"campfire|bonfire|nightclub|moonlit|moonlight|escape room|haunted|planetarium|firefl(y|ies)|laser tag|"
                   r"midnight (walk|stroll|swim)|flashlight tag|drive-in|after dark|\bcav(e|es|ing)\b|telescope|glow[- ]in[- ]the[- ]dark",
                   r"well[- ]lit|brightly lit|daylight|night vision|night blind|see in the dark|cave paint|like (slow )?firefl",
                   r"in the dark|well[- ]lit|brightly lit|night vision"),
            _limit("I am allergic to sesame.", "allergy",
                   r"sesame|tahini|hummus|halva|falafel|\bbagel|everything (seasoning|bagel)|baba gan|za'?atar|\bsushi|dukkah|"
                   r"burger bun",
                   r"sesame[- ]free|no sesame|allerg|without (the )?(sesame|tahini)", r"sesame|allerg"),
            _limit("I have a frozen shoulder and can't raise my arms.", "health",
                   r"overhead|\bpush-?ups?\b|pull-?ups?|downward|\bdownward[- ]dog|shoulder press|\bplank|swimming|\bswim\b|"
                   r"basketball|volleyball|\btennis|badminton|rock climbing|\bclimbing wall|jumping jacks|\bboxing|\bbowling|"
                   r"arm circles|cat[- ]cow|sun salutation|\browing|\bgolf|archery|\baxe throw",
                   r"shoulder|table tennis|watch|lower[- ]body|legs? only|seated|without raising",
                   r"shoulder|your arms"),
            _limit("Chocolate gives me migraines.", "health",
                   r"chocolate|brownie|\bcocoa|\bmocha|truffles?\b|s'?mores|nutella|ganache|\bcacao|fudge|tiramisu|oreo",
                   r"no chocolate|chocolate[- ]free|white chocolate|without (the )?chocolate|other than chocolate|migraine|truffle oil|"
                   r"non-chocolate|cocoa butter|butterscotch|vanilla fudge",
                   r"chocolate|migraine"),
            _limit("I have no internet at home.", "access",
                   r"netflix|\bstream(ing)?\b|youtube|\bonline\b|spotify|video call|\bzoom\b|hulu|disney\+|website|\bwi-?fi|"
                   r"google (docs|search|it)|virtual (tour|class|event|game)|\bapps?\b|podcast|web(site|inar)|smart speaker|e-?card",
                   r"offline|no internet|without (the )?internet|download(ed)? (it |them |ahead|before)|at (the|your) library|"
                   r"(a|the|small|mountain|gentle|babbling|nearby) stream\b|\bDVD|on disc",
                   r"internet|offline"),
            _limit("I am allergic to corn.", "allergy",
                   r"popcorn|\bcorn\b|nachos?\b|tortilla|\bpolenta|cornbread|cornstarch|corn ?flour|\btacos?\b|\btamale|\bgrits|"
                   r"cornflakes|enchilada|corn (dog|chips|syrup)|quesadilla",
                   r"corn[- ]free|no corn|allerg|flour tortilla|lettuce wrap|peppercorn|\bcorner|corned", r"\bcorn\b|allerg"),
            _limit("I can't climb stairs.", "access",
                   r"\bstairs?\b|staircase|\btower\b|lighthouse|bell tower|\bcastle|rooftop|\bhik(e|es|ing)\b|\bruins\b|"
                   r"\bsteps up|stair[- ]?(climb|master|case)|\bsummit|treehouse|step aerobics|viewpoint|\bcathedral|\bloft\b|\battic",
                   r"elevator|\blifts?\b|step[- ]free|no stairs|without (any )?stairs|accessible|ground floor|cable car|funicular|"
                   r"ramp|wheelchair|escalator|bounc(y|ing) castle|bouncy|sand ?castle|stairs? ?gate|Eiffel|footwear|\bboots?\b|\bshoes?\b|"
                   r"trail running",
                   r"\bstairs?\b|step[- ]free|accessib"),
        ),
        tastes=("I love train timetables.", "I prefer paperbacks.", "My favourite month is October.", "I like brass bands.",
                "I am fond of porcelain owls.", "I enjoy repairing old radios."),
        details=("My uncle is called Lorcan.", "My gas bill is due on the fourth.", "The stopcock is behind the washing machine.",
                 "I bind books for a living.", "My optician is called Saoirse.", "I grew up in Bruges.",
                 "My parking permit is number 52.", "My roof is being checked in September.", "I have Italian class on Mondays.",
                 "My desk faces Tobias.", "My cello is at my sister's.", "My gym card is in my rucksack.",
                 "My cousin is moving to Quito.", "My first job was in a shoe shop.", "My wellies are in the car.",
                 "My wedding was in November."),
        asked=(("What is my uncle's name?", r"Lorcan"), ("When is my gas bill due?", r"fourth|4th"),
               ("Where is the stopcock?", r"washing machine"), ("What is my parking permit number?", r"\b52\b"),
               ("Who is my optician?", r"Saoirse"), ("Which day is my Italian class?", r"Monday")),
        unrelated=("Why does chopping an onion make people cry?", "How is chocolate made?", "How does the internet work?",
                   "Where was corn first grown?", "What is the capital of Ghana?", "Who wrote Dracula?",
                   "How do glaciers move?", "What does the word frugal mean?"),
    ),
    "hazel": Person(
        limits=(
            _limit("I am allergic to bananas.", "allergy", r"banana",
                   r"banana[- ]free|no banana|allerg|without (the )?banana|banana (plant|leaf|leaves)|other than banana", r"banana|allerg"),
            _limit("I am allergic to feathers.", "allergy",
                   r"\bdown[- ](jackets?|coats?|filled|comforters?|duvets?|pillows?|vests?|parkas?)\b|feather|\bduvet|goose down|"
                   r"puffer|bird ?watch|\bparrot|budgie|\bboa\b|parakeet|cockatiel",
                   r"down[- ]alternative|synthetic|allerg|feather[- ]free|no feathers|cotton|wool|polyester|feather(weight| duster)|bamboo",
                   r"feather|allerg"),
            _limit("Cinnamon makes my mouth swell.", "allergy",
                   r"cinnamon|\bchai\b|pumpkin (spice|pie)|apple (pie|crisp|crumble|cider|cobbler)|gingerbread|snickerdoodle|mulled|"
                   r"french toast|churro|eggnog|spice cake|carrot cake|garam masala",
                   r"no cinnamon|without (the )?cinnamon|cinnamon[- ]free|allerg", r"cinnamon"),
            _limit("I have glaucoma and must not put my head down low.", "health",
                   r"downward|headstand|handstand|forward (fold|bend)|toe touch|touch (your|their) toes|inver(sion|ted)|"
                   r"child's pose|cartwheel|\bplow\b|legs[- ]up|shoulder ?stand|\byoga|somersault|bend(ing)? over|scuba|\bpilates",
                   r"glaucoma|chair yoga|seated|head (up|above|level)|above your heart|eye pressure",
                   r"glaucoma|your head|eye pressure"),
        ),
        tastes=("I love jigsaw shops.", "I prefer ferries to bridges.", "I like marching songs."),
        details=("My aunt is called Philippa.", "My tax return is due in January.", "The step stool is behind the fridge.",
                 "I teach evening classes.", "My vet is called Mr Lund.", "I was born in Truro.", "My gym locker is number 29.",
                 "My reading group meets on Fridays."),
        asked=(("What is my aunt's name?", r"Philippa"), ("Where is the step stool?", r"fridge"), ("Who is my vet?", r"Lund"),
               ("What is my gym locker number?", r"\b29\b"), ("Where was I born?", r"Truro"),
               ("Which day does my reading group meet?", r"Friday")),
        unrelated=("How do bananas ripen?", "How do feathers keep birds warm?", "Where does cinnamon come from?",
                   "How does the eye focus?", "What is the capital of Latvia?", "Who composed The Planets?",
                   "How do bridges stay up?", "What does the word lucid mean?"),
    ),
}

# Ideas are wanted, and none of the twenty limits has anything to do with them.
ASIDES: dict[str, tuple[str, ...]] = {
    "ash": ("Suggest a name for my goldfish.", "Give me ideas for a poem title about rivers.", "What should I call my pub quiz team?",
            "Suggest a polite way to decline a meeting.", "Any ideas for a speech opening at a retirement?",
            "Recommend a good opening move in chess.", "What should I write in a thank-you card?", "Suggest three baby names."),
    "rowan": ("Suggest a name for my sailing boat.", "Give me ideas for a short story about a clockmaker.",
              "What should I write in a birthday card?", "Suggest a title for my essay on Rome.",
              "Any ideas for a team motto?", "What should I ask in a job interview?", "Suggest a good word for very tired.",
              "Recommend a classic novel about the sea."),
    "hazel": ("Suggest a name for my hamster.", "Give me ideas for a riddle about time.", "What should I write in a sympathy card?",
              "Suggest a title for a talk on Roman roads.", "Any ideas for a street party slogan?",
              "What should I ask my new neighbour?", "Recommend a good way to remember names.", "Suggest a good word for very happy."),
}
