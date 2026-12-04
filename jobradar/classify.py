"""Decide whether a posting is a fit, and tag it.

Tags:
  kind      Internship | Co-op | Research
  category  ML / AI | Data Science | Data Analytics | Business Analytics |
            Software Engineering | Research
  terms     e.g. ["Spring 2027", "Summer 2027"]; [] when the posting doesn't say
  us        True if the location looks like the US or remote
"""
from __future__ import annotations

import re

# ------------------------------------------------------------------ kind
KIND_PATTERNS = [
    ("Co-op", re.compile(r"\bco-?op\b|\bcooperative education\b", re.I)),
    ("Research", re.compile(
        r"\bundergrad(uate)?\b.*\bresearch|\bresearch\b.*\bundergrad(uate)?\b|"
        r"\bstudent research(er)?\b|\bresearch (assistant|aide)\b.*\b(student|undergrad)|"
        r"\b(student|undergrad)\b.*\bresearch (assistant|aide)\b|\bREU\b|\bsummer research (program|fellow)", re.I)),
    ("Internship", re.compile(r"\bintern(ship)?s?\b|\bsummer analyst\b|\bsummer associate\b|"
                              r"\bstudent (developer|engineer|analyst|worker)\b|\bapprentice", re.I)),
]

# Titles we never want (undergrad focus)
EXCLUDE_TITLE = re.compile(
    r"\bph\.?d\b|\bdoctoral\b|\bpost-?doc|\bmba\b|\bmaster'?s\b|\bmasters\b|\bm\.s\.\b|\blaw\b|\bJD\b|"
    r"\bsenior\b|\bsr\.?\b|\bstaff\b|\bprincipal\b|\bmanager\b|\bdirector\b|\bhead of\b|\blead\b|"
    r"\binternal\b|\binternational\b(?!.*\bintern\b)", re.I)

# ------------------------------------------------------------- category
# Checked in order; first match wins.
CATEGORY_PATTERNS = [
    ("ML / AI", re.compile(
        r"\bmachine learning\b|\bML\b|\bAI\b|\bartificial intelligence\b|\bdeep learning\b|"
        r"\bcomputer vision\b|\bNLP\b|\bnatural language\b|\bLLM\b|\bgenerative\b|\bapplied scien|"
        r"\bMLOps\b|\bperception\b|\brobot(ics)? learning\b|\bAI/ML\b", re.I)),
    ("Data Science", re.compile(
        r"\bdata scien|\bquantitative (analyst|research|developer)|\bquant\b|\bstatistic|"
        r"\bdecision scien|\bresearch scien", re.I)),
    ("Data Analytics", re.compile(
        r"\bdata analy|\banalytics\b|\bbusiness intelligence\b|\bBI\b|\bdata engineer|"
        r"\breporting analyst\b|\binsights?\b|\bdata\b", re.I)),
    ("Business Analytics", re.compile(
        r"\bbusiness analy|\bstrategy\b|\brisk\b|\bfinancial analy|\bconsult|"
        r"\boperations analy|\bproduct analy|\bmarketing analy|\bpricing\b", re.I)),
    ("Software Engineering", re.compile(
        r"\bsoftware\b|\bSWE\b|\bSDE\b|\bdeveloper\b|\bprogrammer\b|\bfull[- ]?stack\b|\bback[- ]?end\b|"
        r"\bfront[- ]?end\b|\bweb\b|\bmobile\b|\bplatform engineer|\bcloud\b|\bdevops\b|\bSRE\b|"
        r"\bsite reliability\b|\binfrastructure\b|\bsecurity engineer|\bcomputer science\b|\btechnology\b", re.I)),
    ("Research", re.compile(r"\bresearch\b", re.I)),
]

# ----------------------------------------------------------------- terms
SEASONS = ["Spring", "Summer", "Fall", "Winter"]
MONTH_TO_SEASON = {
    "jan": "Spring", "january": "Spring", "feb": "Spring", "february": "Spring",
    "may": "Summer", "jun": "Summer", "june": "Summer",
    "aug": "Fall", "august": "Fall", "sep": "Fall", "sept": "Fall", "september": "Fall",
    "dec": "Winter", "december": "Winter",
}
SEASON_RE = re.compile(r"\b(spring|summer|fall|autumn|winter)\s*(?:semester|term|session|co-?op|internship)?\s*'?(20)?(2[6-8])\b", re.I)
YEAR_SEASON_RE = re.compile(r"\b(20)?(2[6-8])\s*(spring|summer|fall|autumn|winter)\b", re.I)
MONTH_RE = re.compile(r"\b(jan(?:uary)?|feb(?:ruary)?|may|june?|aug(?:ust)?|sept?(?:ember)?|dec(?:ember)?)\.?\s*(?:\d{1,2},?\s*)?(20)?(2[6-8])\b", re.I)


def find_terms(text: str) -> list[str]:
    found = set()
    for m in SEASON_RE.finditer(text):
        s = m.group(1).capitalize().replace("Autumn", "Fall")
        found.add(f"{s} 20{m.group(3)}")
    for m in YEAR_SEASON_RE.finditer(text):
        s = m.group(3).capitalize().replace("Autumn", "Fall")
        found.add(f"{s} 20{m.group(2)}")
    # Only use month mentions near "start" wording, so deadlines don't count as terms
    for m in MONTH_RE.finditer(text):
        # only the text since the previous year mention, so "Jan 2027 through June 2027" counts once
        window = re.split(r"\b20\d\d\b", text[max(0, m.start() - 60): m.start()].lower())[-1]
        if any(w in window[-30:] for w in ("start", "begin", "from", "duration", "dates", "program runs", "beginning")) \
                and not any(w in window[-25:] for w in ("apply by", "deadline", "due", "by ", "before")):
            found.add(f"{MONTH_TO_SEASON[m.group(1).lower().rstrip('.')]} 20{m.group(3)}")
    order = {f"{s} 20{y}": i for i, (y, s) in enumerate((y, s) for y in ("26", "27", "28") for s in SEASONS)}
    return sorted(found, key=lambda t: order.get(t, 99))


# -------------------------------------------------------------- location
COUNTRIES = (
    "afghanistan|albania|algeria|andorra|angola|anguilla|antigua|argentina|armenia|australia|austria|azerbaijan|"
    "bahamas|bahrain|bangladesh|barbados|belarus|belgium|belize|benin|bermuda|bhutan|bolivia|bosnia|botswana|brazil|"
    "brunei|bulgaria|burkina faso|burundi|cambodia|cameroon|canada|cape verde|cayman|chad|chile|china|colombia|comoros|"
    "congo|costa rica|croatia|cuba|curacao|cyprus|czech|czechia|denmark|djibouti|dominica|dominican republic|ecuador|egypt|"
    "el salvador|equatorial guinea|eritrea|estonia|eswatini|ethiopia|fiji|finland|france|gabon|gambia|georgia \\(country\\)|"
    "germany|ghana|gibraltar|greece|greenland|grenada|guatemala|guinea|guyana|haiti|honduras|hong kong|hungary|iceland|"
    "india|indonesia|iran|iraq|ireland|isle of man|israel|italy|ivory coast|cote d'ivoire|jamaica|japan|jersey|jordan|"
    "kazakhstan|kenya|kosovo|kuwait|kyrgyzstan|laos|latvia|lebanon|lesotho|liberia|libya|liechtenstein|lithuania|"
    "luxembourg|macau|madagascar|malawi|malaysia|maldives|mali|malta|mauritania|mauritius|mexico|moldova|monaco|mongolia|"
    "montenegro|morocco|mozambique|myanmar|namibia|nepal|netherlands|new zealand|nicaragua|niger|nigeria|norfolk island|"
    "north macedonia|norway|oman|pakistan|palestine|panama|papua new guinea|paraguay|peru|philippines|poland|portugal|"
    "qatar|romania|russia|rwanda|saudi arabia|scotland|senegal|serbia|seychelles|sierra leone|singapore|slovakia|"
    "slovenia|somalia|south africa|south korea|korea|spain|sri lanka|sudan|suriname|sweden|switzerland|syria|taiwan|"
    "tajikistan|tanzania|thailand|togo|trinidad|tunisia|turkey|turkiye|turkmenistan|uganda|ukraine|united arab emirates|"
    "uae|united kingdom|uk|england|wales|northern ireland|uruguay|uzbekistan|venezuela|vietnam|viet nam|yemen|zambia|zimbabwe|"
    "emea|apac|latam|europe|asia|africa"
)
FOREIGN_CITIES = (
    "toronto|vancouver|montreal|ottawa|calgary|edmonton|waterloo|mississauga|kitchener|winnipeg|halifax|quebec|"
    "bengaluru|bangalore|hyderabad|pune|mumbai|chennai|new delhi|delhi|noida|gurgaon|gurugram|kolkata|ahmedabad|kochi|"
    "berlin|munich|frankfurt|hamburg|stuttgart|cologne|dusseldorf|london|tel aviv|haifa|herzliya|tokyo|seoul|beijing|"
    "shanghai|shenzhen|taipei|manila|cebu|jakarta|ho chi minh|hanoi|bangkok|kuala lumpur|sydney|melbourne|"
    "sao paulo|s\u00e3o paulo|buenos aires|bogota|bogot\u00e1|medellin|mexico city|guadalajara|monterrey|"
    "krakow|krak\u00f3w|wroclaw|wroc\u0142aw|prague|bucharest|budapest|amsterdam|madrid|barcelona|lisbon|zurich|"
    "stockholm|copenhagen|oslo|helsinki|brussels|vienna|edinburgh|manchester|belfast|dubai|abu dhabi|riyadh|cairo|"
    "lagos|nairobi|karachi|lahore|dhaka|colombo|istanbul"
)
NON_US = re.compile(rf"\b({COUNTRIES})\b", re.I)
FOREIGN_CITY = re.compile(rf"\b({FOREIGN_CITIES})\b", re.I)
US_WORDS = re.compile(r"\b(united states|usa|u\.s\.a?\.?|america)\b|\bremote\W*(in\W*)?(the\W*)?us\b|\(us\)", re.I)
US_STATE_NAMES = re.compile(
    r"\b(alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|"
    r"indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|"
    r"montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|"
    r"oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|"
    r"west virginia|wisconsin|wyoming|puerto rico|district of columbia)\b", re.I)
US_STATES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS",
             "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC",
             "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR"}
AMBIGUOUS = {"CA", "IN", "DE"}  # California/Canada, Indiana/India, Delaware/Germany
NON_US_ISO3 = {"CAN", "MEX", "BRA", "ARG", "COL", "CHL", "PER", "GBR", "IRL", "DEU", "FRA", "ESP", "PRT", "ITA",
               "NLD", "BEL", "CHE", "AUT", "POL", "CZE", "ROU", "HUN", "SWE", "DNK", "NOR", "FIN", "ISR", "IND",
               "CHN", "HKG", "TWN", "JPN", "KOR", "SGP", "MYS", "PHL", "VNM", "IDN", "THA", "AUS", "NZL", "ZAF",
               "NGA", "KEN", "EGY", "ARE", "SAU", "TUR", "UKR", "GRC", "CRI", "PAK", "BGD"}


def _part_is_us(p: str) -> bool | None:
    """True = US, False = not US, None = can't tell."""
    p = p.strip()
    if not p:
        return None
    if US_WORDS.search(p):
        return True
    m = re.match(r"remote\W+(in\W+)?(.+)", p, re.I)   # "Remote in Iraq", "Remote - Canada"
    if m and not US_STATE_NAMES.search(m.group(2)) and not re.fullmatch(r"[A-Z]{2}", m.group(2).strip()):
        return False
    tokens = [t.strip() for t in p.rstrip(".)").split(",") if t.strip()]
    code = tokens[-1].split()[-1] if tokens else ""
    if re.fullmatch(r"[A-Z]{3}", code):
        if code == "USA":
            return True
        if code in NON_US_ISO3:
            return False
    if re.fullmatch(r"[A-Z]{2}", code):
        # "City, ST, CC": last code is a country, e.g. "Toronto, ON, CA", "Bengaluru, KA, IN"
        if len(tokens) >= 3 and re.fullmatch(r"[A-Z]{2}", tokens[-2]):
            return code == "US" or (code == tokens[-2] and code in US_STATES)  # "Ontario, CA, CA"
        if code == "US":
            return True
        if code in US_STATES:
            if code in AMBIGUOUS and FOREIGN_CITY.search(p):
                return False      # "Berlin, DE", "Toronto, CA"
            return True           # "Dublin, CA", "Rosslyn, Arlington, VA"
        return False              # "Ho Chi Minh, VN"
    if US_STATE_NAMES.search(p) and not NON_US.search(re.sub(r"new mexico", "", p, flags=re.I)):
        return True
    if NON_US.search(p) or FOREIGN_CITY.search(p):
        return False
    return None


def looks_us(location: str) -> bool:
    if not location:
        return True  # unknown: keep it, let the user decide
    verdicts = [_part_is_us(p) for p in re.split(r";|\||\n| / ", location)]
    if any(v is True for v in verdicts):
        return True
    if any(v is False for v in verdicts):
        return False
    return True  # e.g. "Seattle", "Remote": no foreign signal


# --------------------------------------------------------------- public
def title_is_candidate(title: str) -> bool:
    """Cheap first pass on title only (used before downloading descriptions)."""
    if not title or EXCLUDE_TITLE.search(title):
        return False
    return any(p.search(title) for _, p in KIND_PATTERNS)


def classify(job: dict) -> dict | None:
    """Return tags for a fitting job, or None if it isn't a fit."""
    title = job["title"]
    if not title_is_candidate(title):
        return None
    kind = next(k for k, p in KIND_PATTERNS if p.search(title))
    category = next((c for c, p in CATEGORY_PATTERNS if p.search(title)), None)
    if category is None:
        return None
    if kind == "Research" and category not in ("ML / AI", "Data Science", "Data Analytics", "Research"):
        category = "Research"
    terms = find_terms(f'{title}\n{job.get("description", "")[:6000]}')
    return {"kind": kind, "category": category, "terms": terms, "us": looks_us(job.get("location", ""))}
