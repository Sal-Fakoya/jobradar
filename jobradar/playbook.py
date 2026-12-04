"""AI playbook for your best matches: why you fit, the gaps to fix, tailored resume
bullets, likely interview questions, and a ready-to-send outreach note.

Works with any OpenAI-compatible chat API (Gemini, Groq, OpenRouter, OpenAI...).
Set LLM_API_KEY, and base_url/model in config.toml.

    python -m jobradar.playbook --uid "greenhouse:acme:1"   # one job on demand
    python -m jobradar.playbook --top 10                     # best 10 open jobs without one
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tomllib
from pathlib import Path

import requests

from . import store

PROMPT = """You are a sharp career coach for an undergraduate applying to internships and co-ops.
Use ONLY facts that appear in the resume. Never invent experience, employers, metrics or skills.

RESUME:
{resume}

JOB: {title} at {company} ({location})
DESCRIPTION:
{description}

Return JSON only, with exactly these keys:
{{
 "fit": "2 sentences: the strongest honest reasons this candidate fits",
 "gaps": [{{"gap": "...", "fix": "a concrete fix doable in under 2 weeks"}}],   // top 3 gaps
 "bullets": ["3 resume bullets rewritten from the resume's real content, using this job's keywords"],
 "keywords": ["8-12 ATS keywords from the posting the resume should contain"],
 "questions": ["6 likely interview questions: 3 technical for this role, 3 behavioral"],
 "outreach": "LinkedIn note under 280 characters to a recruiter or alum at {company}. Specific, no flattery, mention {school}, end with one clear ask. Use [Name] for the recipient."
}}"""


def _cfg(root):
    return tomllib.loads((root / "config.toml").read_text())


def generate(cfg, resume: str, job: dict) -> dict:
    key = os.environ.get("LLM_API_KEY")
    if not key:
        raise RuntimeError("LLM_API_KEY not set")
    llm = cfg["llm"]
    body = {
        "model": llm["model"],
        "temperature": 0.3,
        "messages": [{"role": "user", "content": PROMPT.format(
            resume=resume[:6000], title=job["title"], company=job["company"], location=job["location"],
            description=(job["description"] or "")[:7000], school=cfg["contacts"]["school"])}],
    }
    r = requests.post(llm["base_url"].rstrip("/") + "/chat/completions", json=body, timeout=90,
                      headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


def ensure_column(con):
    cols = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    if "playbook" not in cols:
        con.execute("ALTER TABLE jobs ADD COLUMN playbook TEXT")


def fill(con, cfg, resume: str, uids: list[str]) -> int:
    ensure_column(con)
    done = 0
    for uid in uids:
        row = con.execute("SELECT * FROM jobs WHERE uid=?", (uid,)).fetchone()
        if not row:
            print("no such job:", uid)
            continue
        try:
            pb = generate(cfg, resume, dict(row))
        except Exception as e:
            print(f"playbook failed for {row['company']} | {row['title']}: {e}")
            continue
        con.execute("UPDATE jobs SET playbook=? WHERE uid=?", (json.dumps(pb), uid))
        con.commit()
        done += 1
    return done


def auto(con, cfg, resume: str) -> int:
    """Called from run.py: playbooks for the best open matches that don't have one yet."""
    if not os.environ.get("LLM_API_KEY") or not resume:
        return 0
    ensure_column(con)
    llm = cfg["llm"]
    uids = [r[0] for r in con.execute(
        "SELECT uid FROM jobs WHERE active=1 AND playbook IS NULL AND score>=? ORDER BY first_seen DESC, score DESC LIMIT ?",
        (llm["min_score"], llm["max_per_run"]))]
    n = fill(con, cfg, resume, uids)
    if n:
        print(f"wrote {n} AI playbooks")
    return n


def main():
    from .run import ROOT, load_resume
    ap = argparse.ArgumentParser()
    ap.add_argument("--uid", action="append", default=[])
    ap.add_argument("--top", type=int, default=0)
    a = ap.parse_args()
    cfg = _cfg(ROOT)
    con = store.connect(str(ROOT / cfg["paths"]["database"]))
    ensure_column(con)
    uids = list(a.uid)
    if a.top:
        uids += [r[0] for r in con.execute(
            "SELECT uid FROM jobs WHERE active=1 AND playbook IS NULL ORDER BY score DESC LIMIT ?", (a.top,))]
    print("wrote", fill(con, cfg, load_resume(cfg), uids), "playbooks")
    from . import dashboard
    dashboard.render(con, str(ROOT / cfg["paths"]["dashboard"]), 0, cfg)


if __name__ == "__main__":
    main()
