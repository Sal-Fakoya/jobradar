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
NON_US = re.compile(
    r"\b(canada|ontario|toronto|vancouver|montreal|quebec|alberta|british columbia|mexico|brazil|"
    r"argentina|colombia|chile|uk\b|united kingdom|england|london|ireland|dublin|germany|berlin|munich|"
    r"france|paris|spain|madrid|barcelona|portugal|lisbon|italy|netherlands|amsterdam|belgium|"
    r"switzerland|zurich|poland|warsaw|krakow|czech|prague|romania|hungary|sweden|denmark|norway|"
    r"finland|israel|tel aviv|india|bangalore|bengaluru|hyderabad|pune|mumbai|chennai|gurgaon|"
    r"gurugram|noida|delhi|china|beijing|shanghai|shenzhen|hong kong|taiwan|taipei|japan|tokyo|"
    r"korea|seoul|singapore|malaysia|philippines|manila|vietnam|indonesia|australia|sydney|"
    r"melbourne|new zealand|south africa|nigeria|kenya|egypt|uae|dubai|saudi|emea|apac|latam|"
    r"costa rica|guatemala)\b", re.I)
US_WORDS = re.compile(r"\b(united states|usa|u\.s\.|texas|california|new york)\b", re.I)
US = re.compile(r"\b(US|"
                r"AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|"
                r"NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b")


def looks_us(location: str) -> bool:
    if not location:
        return True  # unknown: keep it, let the user decide
    parts = re.split(r";|\|", location)
    for p in parts:
        if US_WORDS.search(p) or US.search(p) or not NON_US.search(p):  # "Remote" alone passes; "Remote - Canada" doesn't
            return True
    return False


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
