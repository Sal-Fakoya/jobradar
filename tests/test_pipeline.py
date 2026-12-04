"""Offline end-to-end test: fake responses in each board's real API format.

    python tests/test_pipeline.py
"""
import json
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

from jobradar import fetchers, notify, playbook, run  # noqa: E402

FAKE_PB = {"fit": "Your PyTorch computer vision research maps directly to this team's perception work.",
           "gaps": [{"gap": "No Spark experience", "fix": "Run a PySpark job on Databricks Community Edition over a public dataset"}],
           "bullets": ["Co-authored fine-grained dog breed discovery research using PyTorch and computer vision"],
           "keywords": ["PyTorch", "computer vision", "Python"],
           "questions": ["Explain how you would evaluate a fine-grained classifier."],
           "outreach": "Hi [Name], I'm a UT Dallas data science student with computer vision research experience. Could I ask you two quick questions about the ML internship team?"}
pushed, llm_calls = [], []


def fake_post(url, **kw):
    if "chat/completions" in url:
        llm_calls.append(url)
        return Fake({"choices": [{"message": {"content": "```json\n" + json.dumps(FAKE_PB) + "\n```"}}]})
    if "ntfy.sh" in url:
        pushed.append(kw["headers"]["Title"])
        return Fake({})
    raise AssertionError(url)


DESC = ("<p>Join our team for a <b>Spring 2027</b> co-op. You will build models in Python, SQL and PyTorch, "
        "work with AWS and Spark, and present findings with Tableau.</p>")

RESPONSES = {
    r"boards-api\.greenhouse\.io/v1/boards/acme/jobs": {"jobs": [
        {"id": 1, "title": "Machine Learning Intern", "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
         "location": {"name": "Dallas, TX"}, "first_published": "2026-12-01T10:00:00Z", "content": "&lt;p&gt;Summer 2027. Python, PyTorch, computer vision.&lt;/p&gt;"},
        {"id": 2, "title": "Senior Software Engineer", "absolute_url": "x", "location": {"name": "Remote"}, "content": ""},
        {"id": 3, "title": "Data Analyst Intern", "absolute_url": "https://boards.greenhouse.io/acme/jobs/3",
         "location": {"name": "London, UK"}, "content": "SQL"},
    ]},
    r"api\.lever\.co/v0/postings/beta": [
        {"id": "abc", "text": "Data Science Co-op", "hostedUrl": "https://jobs.lever.co/beta/abc",
         "categories": {"location": "Remote"}, "createdAt": 1764600000000, "descriptionPlain": "Spring 2027 co-op.",
         "lists": [{"text": "Requirements", "content": "<li>Python</li><li>SQL</li><li>Statistics</li>"}], "additionalPlain": ""}],
    r"api\.ashbyhq\.com/posting-api/job-board/gamma": {"jobs": [
        {"id": "z1", "title": "Software Engineering Intern (Winter 2027)", "location": "New York, NY", "isRemote": False,
         "jobUrl": "https://jobs.ashbyhq.com/gamma/z1", "publishedAt": "2026-12-02T00:00:00Z", "descriptionPlain": "Java, React, AWS"}]},
    r"smartrecruiters\.com/v1/companies/delta/postings/s1": {"jobAd": {"sections": {"jobDescription": {"text": DESC}}}},
    r"smartrecruiters\.com/v1/companies/delta/postings": {"content": [
        {"id": "s1", "name": "Business Analyst Intern", "location": {"city": "Plano", "region": "TX", "country": "us"},
         "releasedDate": "2026-12-01T00:00:00Z"}]},
    r"capitalone\.wd12\.myworkdayjobs\.com/wday/cxs/capitalone/Capital_One/job/": {"jobPostingInfo": {
        "jobDescription": DESC, "location": "McLean, VA", "additionalLocations": ["Plano, TX"], "startDate": "2026-12-01"}},
    r"capitalone\.wd12\.myworkdayjobs\.com/wday/cxs/capitalone/Capital_One/jobs": {"total": 2, "jobPostings": [
        {"title": "Technology Internship Program - Data Science", "externalPath": "/job/McLean-VA/Data-Science-Intern_R1", "locationsText": "2 Locations"},
        {"title": "Director, Data Engineering", "externalPath": "/job/McLean-VA/Director_R2", "locationsText": "McLean, VA"}]},
    r"jpmc\.fa\.oraclecloud\.com/hcmRestApi": {"items": [{"requisitionList": [
        {"Id": "210001", "Title": "2027 Data Science & Machine Learning Summer Associate", "PrimaryLocation": "New York, NY",
         "PostedDate": "2026-11-30", "ShortDescriptionStr": "Summer 2027 program. Python, machine learning."}]}]},
    r"explore\.jobs\.netflix\.net/api/apply/v2/jobs": {"positions": [
        {"id": 790, "name": "Machine Learning Engineer Intern", "locations": ["Los Gatos, California"],
         "canonicalPositionUrl": "https://explore.jobs.netflix.net/careers/job/790", "t_create": 1764600000,
         "job_description": "Summer 2027. PyTorch, Spark, Python."}]},
}


class Fake:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.headers = data, status, {}

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"{self.status_code} error", response=self)

    def json(self):
        return self.data


throttled = {"n": 0}


def route(url, **kw):
    if "gone-co" in url:
        return Fake({}, 404)
    if "myworkdayjobs.com" in url and throttled["n"] == 0:
        throttled["n"] += 1
        return Fake({}, 429)  # Workday says slow down once
    for pat, data in RESPONSES.items():
        if re.search(pat, url):
            return Fake(data)
    raise AssertionError(f"unexpected url {url}")


def main():
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(ROOT / "config.toml", tmp / "config.toml")
    (tmp / "companies.json").write_text(json.dumps([
        {"ats": "greenhouse", "slug": "acme", "company": "Acme"},
        {"ats": "lever", "slug": "beta", "company": "Beta"},
        {"ats": "ashby", "slug": "gamma", "company": "Gamma"},
        {"ats": "smartrecruiters", "slug": "delta", "company": "Delta"},
        {"ats": "workday", "tenant": "capitalone", "wd": "wd12", "site": "Capital_One", "company": "Capital One"},
        {"ats": "greenhouse", "slug": "gone-co", "company": "Gone Co"},
    ]))
    shutil.copy(ROOT / "companies_extra.json", tmp / "companies_extra.json")
    (tmp / "resume.txt").write_text("Data Science student. Python, pandas, NumPy, SQL, PyTorch, scikit-learn, "
                                    "computer vision research, machine learning, statistics, Git.")
    (tmp / "data").mkdir()
    fetchers.session.request = lambda method, url, **kw: route(url)
    fetchers.time.sleep = lambda s: None
    run.ROOT = tmp
    playbook.requests.post = fake_post
    notify.requests.post = fake_post
    os.environ.update(LLM_API_KEY="test", NTFY_TOPIC="test-topic")

    run.main([])
    print("llm calls:", len(llm_calls), "| pushes:", pushed)
    assert pushed and llm_calls
    con = sqlite3.connect(tmp / "data/jobs.db")
    rows = con.execute("SELECT company, title, kind, category, terms, round(score), missing FROM jobs ORDER BY score DESC").fetchall()
    for r in rows:
        print(r)
    titles = {r[1] for r in rows}
    assert "Senior Software Engineer" not in titles
    assert "Director, Data Engineering" not in titles
    assert "Data Analyst Intern" not in titles, "London role should be filtered (us_only)"
    assert len(rows) == 7, len(rows)
    assert throttled["n"] == 1, "Workday 429 should have been retried"
    assert "greenhouse:gone-co" in json.loads((tmp / "data/dead_boards.json").read_text())
    html = (tmp / "docs/index.html").read_text()
    assert "Copy message" in html and "Alumni at" in html
    assert "Capital One" in html and "JPMorgan Chase" in html

    # second run: nothing new, nothing closed, no repeat alerts or LLM calls
    n_llm, n_push = len(llm_calls), len(pushed)
    run.main([])
    assert (len(llm_calls), len(pushed)) == (n_llm, n_push)
    assert con.execute("SELECT count(*) FROM jobs WHERE active=1").fetchone()[0] == 7
    shutil.copy(tmp / "docs/index.html", ROOT / "tests/sample_dashboard.html")
    print("OK")


if __name__ == "__main__":
    main()
