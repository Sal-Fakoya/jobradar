"""Build companies.json: the list of career boards to watch.

Discovers company job boards (Greenhouse, Lever, Ashby, Workday, SmartRecruiters)
from SimplifyJobs' public listing files on GitHub. Only the board identifiers are
kept; jobs are always fetched straight from each company's own board.

Usage: python scripts/build_companies.py [extra_listings.json ...]
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

SOURCES = [
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
]

PATTERNS = {
    "greenhouse": re.compile(r"greenhouse\.io/(?:embed/job_app\?for=|v1/boards/)?([\w-]+)"),
    "lever": re.compile(r"jobs\.lever\.co/([\w.-]+)"),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)"),
    "workday": re.compile(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)"),
    "smartrecruiters": re.compile(r"smartrecruiters\.com/([\w-]+)"),
}
SKIP_SLUGS = {"embed", "job", "jobs", "v1", "boards", "oneclick-ui", "company"}


def board_from_url(url: str):
    for ats, pat in PATTERNS.items():
        m = pat.search(url or "")
        if not m:
            continue
        if ats == "workday":
            tenant, wd, site = m.groups()
            if site in SKIP_SLUGS or site == "job":
                return None
            return {"ats": ats, "tenant": tenant, "wd": wd, "site": site}
        slug = m.group(1)
        if slug.lower() in SKIP_SLUGS:
            return None
        return {"ats": ats, "slug": slug}
    return None


def key(b):
    return (b["ats"], b.get("slug") or f'{b["tenant"]}/{b["wd"]}/{b["site"]}').lower() if False else \
        (b["ats"], (b.get("slug") or f'{b["tenant"]}/{b["wd"]}/{b["site"]}').lower())


def main():
    listings = []
    for path in sys.argv[1:]:
        listings += json.loads(Path(path).read_text())
    if not sys.argv[1:]:
        for src in SOURCES:
            print("downloading", src)
            with urllib.request.urlopen(src, timeout=60) as r:
                listings += json.load(r)

    boards = {}
    for item in listings:
        b = board_from_url(item.get("url", ""))
        if not b:
            continue
        k = key(b)
        if k not in boards:
            b["company"] = item.get("company_name", "").strip()
            boards[k] = b

    # Keep any boards you added by hand in companies_extra.json
    extra = Path("companies_extra.json")
    if extra.exists():
        for b in json.loads(extra.read_text()):
            boards[key(b)] = b

    out = sorted(boards.values(), key=lambda b: (b["ats"], b["company"].lower()))
    Path("companies.json").write_text(json.dumps(out, indent=1))
    counts = {}
    for b in out:
        counts[b["ats"]] = counts.get(b["ats"], 0) + 1
    print(f"wrote {len(out)} boards:", counts)


if __name__ == "__main__":
    main()
