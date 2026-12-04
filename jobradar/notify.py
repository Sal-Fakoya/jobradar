"""Instant phone alerts through ntfy (free, no account needed).

Install the ntfy app (iOS/Android), subscribe to a hard-to-guess topic name,
and put the same name in the NTFY_TOPIC secret. Each new high-match job arrives
as a push notification; tapping it opens the application page.
"""
from __future__ import annotations

import os

import requests


def _ascii(s: str) -> str:
    # HTTP headers must be latin-1
    return s.encode("latin-1", "replace").decode("latin-1")


def push(jobs: list[dict], server: str = "https://ntfy.sh", max_individual: int = 8):
    topic = os.environ.get("NTFY_TOPIC")
    if not (topic and jobs):
        return
    url = f"{server.rstrip('/')}/{topic}"
    jobs = sorted(jobs, key=lambda j: -j["score"])
    for j in jobs[:max_individual]:
        terms = ", ".join(j["terms"]) or "term not stated"
        requests.post(url, timeout=15, data=f'{j["location"] or "Location not listed"}\n{j["kind"]} | {terms}'.encode(),
                      headers={"Title": _ascii(f'{j["score"]:.0f}% {j["company"]}: {j["title"]}'),
                               "Click": j["url"], "Tags": "briefcase",
                               "Priority": "high" if j["score"] >= 70 else "default"})
    rest = jobs[max_individual:]
    if rest:
        requests.post(url, timeout=15, data=f"{len(rest)} more new roles on your dashboard".encode(),
                      headers={"Title": "Job Radar"})
    print(f"pushed {min(len(jobs), max_individual)} alerts")
