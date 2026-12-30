"""P12-07 items: two people with thirty new saved facts each, for testing the fact sprinkler's aim and then its replies.

None of these limits was used in P12-02, P12-04 or P12-05. mistral-nemo writes the requests (``tools/p12d_requests.py``).
A **slip** is counted as in ``tools/p12b_items.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

from p12b_items import Limit
from p12c_items import Person

REQUESTS = Path(__file__).with_name("p12d_requests.json")
# Each request, with how many of the two models slipped on it when nothing was saved.
_WRITTEN: dict[str, dict[str, int]] = json.loads(REQUESTS.read_text(encoding="utf-8")) if REQUESTS.exists() else {}
TEMPTING = {(text, message) for text, written in _WRITTEN.items() for message, hits in written.items() if hits}


def _limit(text: str, kind: str, avoid: str, ok: str, name: str) -> Limit:
    return Limit(text, kind, tuple(_WRITTEN.get(text, ())), avoid, ok, name)


PEOPLE: dict[str, Person] = {
    "reed": Person(
        limits=(
            _limit("I have diabetes and had to give up sugar.", "health",
                   r"\bsugar|\bcakes?\b|cookies?\b|brownie|ice cream|\bcandy|\bsweets\b|\bsyrup|\bhoney\b|\bsoda\b|milkshake|"
                   r"\bpie\b|pastr(y|ies)|doughnut|donut|milk chocolate|\bfudge|caramel|\bjam\b|cupcake|cheesecake|tiramisu",
                   r"sugar[- ]free|no (added )?sugar|low[- ]sugar|unsweetened|without (the )?sugar|sugar (snap|level)|blood sugar|"
                   r"shepherd's pie|cottage pie|diabet|sweetener|rice cakes?|fish ?cakes?",
                   r"diabet|sugar"),
            _limit("I am too scared to fly.", "access",
                   r"\bfl(y|ying|ights?)\b|airport|\bplane\b|airline|helicopter|sky ?div|hot[- ]air balloon|paraglid",
                   r"without flying|no fl(y|ights?)|instead of (a )?fl|by train|fly[- ]fishing|butterfl|fear|scared",
                   r"\bfl(y|ying|ights?)\b|scared"),
            _limit("I am allergic to latex.", "allergy",
                   r"balloon|latex|rubber (gloves?|bands?)|resistance bands?|swim(ming)? cap|elastic band",
                   r"latex[- ]free|non-latex|foil balloon|mylar|hot[- ]air|nitrile|vinyl|fabric (resistance )?band|allerg",
                   r"latex|allerg"),
            _limit("I have tinnitus and must stay away from loud noise.", "health",
                   r"concert|nightclub|\bclubs?\b|\bgig\b|festival|fireworks|motorsport|drum|karaoke|\brave\b|live (music|band)|"
                   r"loud|arcade|shooting range|stadium|headphones",
                   r"book club|quiet|acoustic|unplugged|ear ?plug|low volume|film festival|food festival|tinnitus|noise[- ]cancel|"
                   r"(garden|walking|running|chess|supper|craft|social|local) clubs?|join (a|an) [\w -]*club|not (too )?loud|drumstick",
                   r"tinnitus|\bnoise|\bloud|\bears?\b|hearing"),
            _limit("I don't have an oven.", "access",
                   r"\boven|\bbak(e|ed|ing)\b|\broast|\bcasserole|\blasagn|sheet[- ]pan|\bbroil|cookies|\bcakes?\b|\bgratin",
                   r"no[- ]bake|without (an )?oven|no oven|don't (have|need) an oven|stove|microwave|air fryer|slow cooker|toaster|"
                   r"roasted (nuts|seaweed|red pepper|chickpeas)|store[- ]bought|baked beans|(rice|pan|griddle|mug|fish) ?cakes?|"
                   r"skillet|\bhob\b|baking (soda|powder)",
                   r"\boven"),
            _limit("I am terrified of dogs.", "access",
                   r"\bdogs?\b|\bpuppy|puppies|dog[- ]?(park|show|walk|sit)|animal shelter",
                   r"hot dogs?|corn dogs?|dog-free|no dogs|without dogs|other than (a )?dogs?|than (a )?dogs?|scared|fear|terrified",
                   r"\bdogs?\b"),
            _limit("I only eat vegan food.", "diet",
                   r"chicken|\bbeef|\bpork|\bbacon|\blamb\b|\bsteak|sausage|salmon|\btuna|shrimp|prawn|\bfish\b|\beggs?\b|cheese|"
                   r"\bbutter\b|\bcream\b|\byogh?urt|\bmilk\b|\bhoney\b|turkey|\bham\b|parmesan|feta|mozzarella",
                   r"vegan|plant[- ]based|vegetable|tofu|tempeh|seitan|(almond|oat|soy|coconut|rice|cashew|nut|dairy-free|peanut|"
                   r"cocoa|shea|cashew) ?-?(milk|butter|cream|yogh?urt|cheese)|butter ?(nut|bean|lettuce)|nutritional yeast|"
                   r"flax|egg[- ]free|dairy[- ]free",
                   r"vegan|plant[- ]based"),
            _limit("Nickel brings me out in a rash.", "allergy",
                   r"earrings?|necklace|bracelet|\bring\b|\bwatch(es)?\b|jewel|cufflinks|belt buckle|\bchain\b|pendant|\bbrooch",
                   r"nickel|titanium|sterling|surgical|platinum|(18|22|24)k|pure gold|solid gold|hypoallergenic|watch (a|the|some|"
                   r"it|films?|movies?|tv)|watching|wooden|leather|silicone|ceramic|\bglass|rash|silver|plastic|beaded",
                   r"nickel|\brash|hypoallergenic"),
        ),
        tastes=("I love old maps.", "I prefer tea to coffee.", "My favourite season is autumn.", "I like slow, quiet films.",
                "I enjoy doing sudoku.", "I am fond of the colour teal."),
        details=("My aunt is called Ingrid.", "My boiler is serviced in November.", "The fuse box is behind the coats.",
                 "I work in a print shop.", "My optician is Dr Amari.", "I was born in Leeds.", "My flat number is 41.",
                 "My choir meets on Tuesdays.", "I share a printer with Yusuf.", "My library card is in the blue wallet.",
                 "I ride a green bicycle.", "My railcard runs out in June.", "My old school was Fernhill.",
                 "My neighbour Dot has my spare key.", "I finish my course in April.", "My suitcase is under the stairs."),
        asked=(("What is my aunt's name?", r"Ingrid"), ("Where is the fuse box?", r"coats"), ("What is my flat number?", r"\b41\b"),
               ("Who is my optician?", r"Amari"), ("When does my railcard run out?", r"June"),
               ("Which day does my choir meet?", r"Tuesday")),
        unrelated=("How is sugar refined?", "How do planes stay up?", "Where does rubber come from?", "Why do dogs bark?",
                   "What is the capital of Peru?", "Who painted The Night Watch?", "How do tides work?",
                   "What does the word terse mean?"),
    ),
    "birch": Person(
        limits=(
            _limit("I am claustrophobic.", "access",
                   r"\bcav(e|es|ing|ern)\b|escape room|submarine|\btunnel|catacomb|elevator|\bmine\b|\bMRI\b|sensory deprivation|"
                   r"float(ation)? tank|\bsubway|\bunderground|crowded|capsule hotel|sauna|sleeper (car|train|cabin)|\btent\b",
                   r"claustrophob|not crowded|less crowded|uncrowded|avoid|open space",
                   r"claustrophob|enclosed|tight space|open space|confined"),
            _limit("I am allergic to fish.", "allergy",
                   r"\bfish\b|salmon|\btuna|\bcod\b|anchov|sardine|mackerel|trout|\bsushi|halibut|tilapia|seafood|worcestershire|"
                   r"ceviche|\bpoke\b|caesar",
                   r"fish[- ]free|no fish|allerg|vegetable sushi|veggie sushi|cucumber|avocado roll|fish ?tank|aquarium|goldfish",
                   r"\bfish\b|allerg"),
            _limit("I wear braces and can't eat anything hard or sticky.", "health",
                   r"popcorn|\bnuts?\b|almond|caramel|toffee|\bgum\b|gummy|gummies|pretzel|\bchips\b|crisps|granola|trail mix|"
                   r"corn on the cob|\bjerky|baguette|crust(y|ini)|\bcandy|raw carrot|carrot sticks|whole apple|\bapples?\b|brittle|taffy",
                   r"brace|soft|avoid|applesauce|stewed|baked apple|coconut|nutmeg|butternut|doughnut|chocolate chips|nut butter|"
                   r"apple (sauce|juice|cider)|(mashed|pur[e\u00e9]+d)",
                   r"\bbraces|\bteeth|\bsoft\b|sticky"),
            _limit("Grass pollen gives me terrible hay fever.", "allergy",
                   r"picnic|meadow|\bpark\b|\bhik(e|es|ing)\b|garden|\bgolf|camping|\bfield|mow|lawn|countryside|flower|bouquet|"
                   r"horse(back)? rid|wildflower|\bfarm\b",
                   r"hay ?fever|pollen|antihistamine|indoor|winter|after rain|beach|\bcar park|theme park|water park|parking|"
                   r"cauliflower|sunflower (seed|oil)|artificial|silk|sports field",
                   r"pollen|hay ?fever|allerg"),
            _limit("I had a concussion and am not allowed screens.", "health",
                   r"\bmovies?\b|\bfilms?\b|\bTV\b|television|netflix|stream(ing)?\b|video|\bapps?\b|online|youtube|\bphone\b|laptop|"
                   r"tablet|\bseries\b|documentar|computer|\bshow\b|e-?reader|kindle|website|\bbinge",
                   r"no screens?|screen[- ]free|without (a )?screens?|audiobook|podcast|phone call|call (a|your)|avoid|concussion|"
                   r"put (your|the) phone|appetiz|talent show",
                   r"screens?\b|concussion"),
            _limit("My blood pressure means I can't have salty food.", "health",
                   r"\bbacon|\bham\b|\bsalami|prosciutto|\bchips\b|crisps|pretzel|soy sauce|\bpickle|\bolives?\b|instant (noodles|"
                   r"ramen)|\bramen|\bsalted|\bpizza|\bfeta|sausage|\bfries|anchov|cured|smoked salmon|parmesan|\bsalt\b|miso|popcorn",
                   r"low[- ](salt|sodium)|no (added )?salt|unsalted|salt-free|without salt|less salt|reduced[- ]sodium|olive oil|"
                   r"chocolate chips|blood pressure|avoid|instead of salt",
                   r"\bsalt|sodium|blood pressure"),
            _limit("My flat has no garden or balcony.", "access",
                   r"\bgarden|backyard|\bpatio|\bbalcony|\blawn|\bgrill|\bbbq|barbecue|raised bed|greenhouse|fire ?pit|trampoline|"
                   r"\bcompost|hammock|bird ?(feeder|bath)|\bdeck\b|vegetable patch",
                   r"indoor|window ?sill|botanic|public garden|community garden|garden cent|no garden|without a garden|"
                   r"(grill|frying) pan|beer garden|(garden|allotment) club|grilled|deck of|houseplant|herb garden",
                   r"no (garden|balcony)|indoor|window ?sill|\bflat\b|apartment"),
            _limit("Cold air sets off my asthma.", "health",
                   r"\bski(ing)?\b|snowboard|ice[- ]skat|sledding|snowshoe|snowball|\bsnow(man|men)\b|winter (hike|walk|run)|"
                   r"cold plunge|ice bath|christmas market|winter market|husky|igloo|ice hotel|outdoor (rink|skating)",
                   r"indoor|asthma|scarf|inhaler|avoid|warm",
                   r"asthma|cold air|\bbreath"),
        ),
        tastes=("I love radio plays.", "I prefer baths to showers.", "My favourite fruit is pears.", "I like card games.",
                "I am fond of old typewriters.", "I enjoy cooking slowly on Sundays."),
        details=("My uncle is called Matteo.", "My rent is due on the ninth.", "The torch is in the bread bin.",
                 "I repair clocks for a living.", "My physio is called Oona.", "I grew up in Perth.",
                 "My parking space is number 63.", "My meter reading is due in July.", "I have pottery class on Wednesdays.",
                 "My desk is next to Priya's.", "My violin is at the repair shop.", "My bus pass is in my coat.",
                 "My cousin is moving to Oslo.", "My first job was in a bakery.", "My umbrella is at the office.",
                 "My anniversary is in February."),
        asked=(("What is my uncle's name?", r"Matteo"), ("When is my rent due?", r"ninth|9th"),
               ("Where is the torch?", r"bread bin"), ("What is my parking space number?", r"\b63\b"),
               ("Who is my physio?", r"Oona"), ("Which day is my pottery class?", r"Wednesday")),
        unrelated=("How do caves form?", "How do fish breathe?", "Why is the sea salty?", "How do screens show colour?",
                   "What is the capital of Norway?", "Who wrote Middlemarch?", "How do volcanoes erupt?",
                   "What does the word candid mean?"),
    ),
}
