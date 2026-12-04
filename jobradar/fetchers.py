"""Fetch postings directly from each company's career board.

Every fetcher returns a list of dicts with the same keys:
    uid, company, title, location, url, posted, description, ats

Boards that host thousands of jobs (Workday, SmartRecruiters, Oracle, Eightfold)
are searched server-side for student keywords, and full descriptions are only
downloaded for titles that pass the title filter, to keep runs fast and polite.
"""
from __future__ import annotations

import html
import random
import re
import time
from datetime import datetime, timezone

import requests

from .classify import title_is_candidate

TIMEOUT = 20
UA = {"User-Agent": "jobradar/1.0 (personal internship tracker)"}
STUDENT_SEARCHES = ["intern", "co-op", "student", "research assistant"]

session = requests.Session()
session.headers.update(UA)


RETRY_STATUS = {429, 502, 503, 504}


def _request(method, url, **kw):
    """HTTP with polite retries: on 429/5xx, wait (Retry-After if given, else backoff) and try again."""
    for attempt in range(5):
        r = session.request(method, url, timeout=TIMEOUT, **kw)
        if r.status_code in RETRY_STATUS and attempt < 4:
            try:
                wait = float(r.headers.get("Retry-After", ""))
            except ValueError:
                wait = 3 * 2 ** attempt
            time.sleep(min(wait, 60) + random.uniform(0, 1.5))
            continue
        r.raise_for_status()
        return r.json()


def _get(url, **kw):
    return _request("GET", url, **kw)


def _post(url, payload):
    return _request("POST", url, json=payload,
                    headers={"Content-Type": "application/json", "Accept": "application/json"})


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


def _iso_from_ms(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


def _job(board, uid, title, location, url, posted, description):
    return {
        "uid": f'{board["ats"]}:{uid}',
        "company": board.get("company") or board.get("slug") or board.get("tenant"),
        "title": (title or "").strip(),
        "location": (location or "").strip(),
        "url": url,
        "posted": posted,
        "description": description or "",
        "ats": board["ats"],
    }


# ---------------------------------------------------------------- Greenhouse
def fetch_greenhouse(board):
    slug = board["slug"]
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"})
    return [
        _job(board, f'{slug}:{j["id"]}', j.get("title"), (j.get("location") or {}).get("name"),
             j.get("absolute_url"), j.get("first_published") or j.get("updated_at"),
             strip_html(j.get("content")))
        for j in data.get("jobs", [])
    ]


# --------------------------------------------------------------------- Lever
def fetch_lever(board):
    slug = board["slug"]
    data = _get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
    out = []
    for j in data:
        lists = "\n".join(
            f'{l.get("text", "")}\n{strip_html(l.get("content"))}' for l in j.get("lists", []))
        desc = "\n".join(filter(None, [j.get("descriptionPlain"), lists, j.get("additionalPlain")]))
        cats = j.get("categories") or {}
        out.append(_job(board, f'{slug}:{j["id"]}', j.get("text"), cats.get("location"),
                        j.get("hostedUrl"), _iso_from_ms(j.get("createdAt")), desc))
    return out


# --------------------------------------------------------------------- Ashby
def fetch_ashby(board):
    slug = board["slug"]
    data = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        loc = j.get("location") or ""
        if j.get("isRemote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        out.append(_job(board, f'{slug}:{j["id"]}', j.get("title"), loc, j.get("jobUrl"),
                        j.get("publishedAt"), j.get("descriptionPlain") or strip_html(j.get("descriptionHtml"))))
    return out


# ----------------------------------------------------------- SmartRecruiters
def fetch_smartrecruiters(board, max_pages=10):
    slug = board["slug"]
    base = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    out, seen = [], set()
    for q in STUDENT_SEARCHES:
        for page in range(max_pages):
            data = _get(base, params={"q": q, "limit": 100, "offset": page * 100})
            items = data.get("content", [])
            for j in items:
                if j["id"] in seen or not title_is_candidate(j.get("name", "")):
                    continue
                seen.add(j["id"])
                loc = j.get("location") or {}
                loc_s = ", ".join(filter(None, [loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()]))
                if loc.get("remote"):
                    loc_s += " (Remote)"
                desc = ""
                try:
                    d = _get(f'{base}/{j["id"]}')
                    secs = (d.get("jobAd") or {}).get("sections") or {}
                    desc = "\n".join(strip_html((secs.get(k) or {}).get("text"))
                                     for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
                except requests.RequestException:
                    pass
                out.append(_job(board, f'{slug}:{j["id"]}', j.get("name"), loc_s,
                                f'https://jobs.smartrecruiters.com/{slug}/{j["id"]}', j.get("releasedDate"), desc))
            if len(items) < 100:
                break
    return out


# ------------------------------------------------------------------- Workday
def fetch_workday(board, max_pages=5):
    t, wd, site = board["tenant"], board["wd"], board["site"]
    host = f"https://{t}.{wd}.myworkdayjobs.com"
    api = f"{host}/wday/cxs/{t}/{site}"
    out, seen = [], set()
    for q in STUDENT_SEARCHES:
        for page in range(max_pages):
            data = _post(f"{api}/jobs", {"appliedFacets": {}, "limit": 20, "offset": page * 20, "searchText": q})
            posts = data.get("jobPostings", [])
            for j in posts:
                path = j.get("externalPath")
                if not path or path in seen or not title_is_candidate(j.get("title", "")):
                    continue
                seen.add(path)
                desc, posted, loc = "", None, j.get("locationsText", "")
                try:
                    d = _get(f"{api}{path}").get("jobPostingInfo", {})
                    desc = strip_html(d.get("jobDescription"))
                    posted = d.get("startDate")
                    loc = d.get("location") or loc
                    extra = d.get("additionalLocations") or []
                    if extra:
                        loc = "; ".join([loc] + extra)
                except requests.RequestException:
                    pass
                out.append(_job(board, f"{t}:{path}", j.get("title"), loc, f"{host}/{site}{path}", posted, desc))
            if len(posts) < 20:
                break
    return out


# --------------------------------------------------- Oracle HCM (e.g. JPMC)
def fetch_oracle(board, max_pages=5):
    host, site = board["host"], board["site"]
    api = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    out, seen = [], set()
    for q in STUDENT_SEARCHES:
        for page in range(max_pages):
            finder = f'findReqs;siteNumber={site},facetsList=NONE,limit=100,offset={page * 100},keyword="{q}"'
            data = _get(api, params={"onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder})
            items = (data.get("items") or [{}])[0]
            reqs = items.get("requisitionList", [])
            for j in reqs:
                jid = j.get("Id")
                if jid in seen or not title_is_candidate(j.get("Title", "")):
                    continue
                seen.add(jid)
                locs = [j.get("PrimaryLocation", "")] + [s.get("Name", "") for s in j.get("secondaryLocations") or []]
                desc = "\n".join(filter(None, [j.get("ShortDescriptionStr"), j.get("ExternalResponsibilitiesStr"),
                                                j.get("ExternalQualificationsStr")]))
                out.append(_job(board, f"{host}:{jid}", j.get("Title"), "; ".join(filter(None, locs)),
                                f'{board["public_base"]}{jid}', j.get("PostedDate"), strip_html(desc)))
            if len(reqs) < 100:
                break
    return out


# --------------------------------------------------- Eightfold (e.g. Netflix)
def fetch_eightfold(board, max_pages=5):
    host, domain = board["host"], board["domain"]
    api = f"https://{host}/api/apply/v2/jobs"
    out, seen = [], set()
    for q in STUDENT_SEARCHES:
        for page in range(max_pages):
            data = _get(api, params={"domain": domain, "query": q, "start": page * 10, "num": 10})
            positions = data.get("positions", [])
            for j in positions:
                jid = j.get("id")
                if jid in seen or not title_is_candidate(j.get("name", "")):
                    continue
                seen.add(jid)
                desc = j.get("job_description", "")
                if not desc:
                    try:
                        desc = _get(f"{api}/{jid}", params={"domain": domain}).get("job_description", "")
                    except requests.RequestException:
                        pass
                out.append(_job(board, f"{domain}:{jid}", j.get("name"),
                                "; ".join(j.get("locations") or [j.get("location", "")]),
                                j.get("canonicalPositionUrl") or f"https://{host}/careers/job/{jid}",
                                _iso_from_ms((j.get("t_create") or 0) * 1000) if j.get("t_create") else None,
                                strip_html(desc)))
            if len(positions) < 10:
                break
    return out


FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
    "workday": fetch_workday,
    "oracle": fetch_oracle,
    "eightfold": fetch_eightfold,
}


def fetch_board(board):
    return FETCHERS[board["ats"]](board)
