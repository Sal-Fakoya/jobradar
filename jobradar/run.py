"""One scan: fetch every board, keep fitting roles, score them, rebuild the dashboard,
and email anything new that scores above your alert threshold.

    python -m jobradar.run                 # full scan
    python -m jobradar.run --limit 50      # quick test on 50 boards
    python -m jobradar.run --only capital  # boards whose company contains "capital"
"""
from __future__ import annotations

import argparse
import json
import os
import smtplib
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.message import EmailMessage
from pathlib import Path

from . import dashboard, match, notify, playbook, store
from .classify import classify
from .fetchers import fetch_board

import requests

SLOW_ATS = {"workday", "oracle", "eightfold"}  # shared hosts that rate-limit per IP


def board_key(b) -> str:
    if b.get("slug") or b.get("domain"):
        return f'{b["ats"]}:{b.get("slug") or b.get("domain")}'
    return f'{b["ats"]}:{b.get("tenant") or b.get("host")}/{b.get("site")}'

ROOT = Path(__file__).resolve().parent.parent


def load_resume(cfg) -> str:
    text = os.environ.get("RESUME_TEXT", "")
    candidates = [ROOT / cfg["resume"]["path"], ROOT / "resume.pdf", ROOT / "resume.txt"]
    for p in candidates:
        if text or not p.exists():
            continue
        if p.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(p).pages)
        else:
            text = p.read_text(encoding="utf-8", errors="ignore")
    if not text.strip():
        print("warning: no resume found (add resume.pdf or resume.txt, or set RESUME_TEXT); match scores will be rough")
    return text


def send_digest(cfg, new_jobs):
    to = os.environ.get("ALERT_EMAIL_TO") or cfg["alerts"].get("email_to")
    user, pw = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    if not (to and user and pw and new_jobs):
        return
    lines = [f'{j["score"]:>4.0f}  {j["company"]} | {j["title"]}\n      {j["location"]}  {", ".join(j["terms"])}\n      {j["url"]}\n'
             for j in sorted(new_jobs, key=lambda j: -j["score"])]
    msg = EmailMessage()
    msg["Subject"] = f"Job Radar: {len(new_jobs)} new role{'s' if len(new_jobs) != 1 else ''}"
    msg["From"], msg["To"] = user, to
    dash = cfg["alerts"].get("dashboard_url", "")
    msg.set_content("New roles that match your filters:\n\n" + "\n".join(lines) + (f"\nDashboard: {dash}\n" if dash else ""))
    with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST", "smtp.gmail.com"), 465) as s:
        s.login(user, pw)
        s.send_message(msg)
    print(f"emailed {len(new_jobs)} new roles to {to}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--no-email", action="store_true")
    args = ap.parse_args(argv)

    cfg = tomllib.loads((ROOT / "config.toml").read_text())
    boards = json.loads((ROOT / "companies.json").read_text())
    extra = ROOT / "companies_extra.json"
    if extra.exists():
        known = {json.dumps(b, sort_keys=True) for b in boards}
        boards += [b for b in json.loads(extra.read_text()) if json.dumps(b, sort_keys=True) not in known]
    dead_path = ROOT / "data" / "dead_boards.json"
    dead = set(json.loads(dead_path.read_text())) if dead_path.exists() else set()
    boards = [b for b in boards if board_key(b) not in dead]
    skip_ats = {a.strip() for a in os.environ.get("JOBRADAR_SKIP_ATS", "").split(",") if a.strip()}
    if skip_ats:  # e.g. Workday blocks GitHub's servers, so the cloud scan leaves it to your laptop
        boards = [b for b in boards if b["ats"] not in skip_ats]
    if args.only:
        boards = [b for b in boards if args.only.lower() in (b.get("company") or "").lower()]
    if args.limit:
        boards = boards[: args.limit]

    # Slow boards (Workday etc.) get a time budget per run. Priority companies and boards
    # that have had fitting roles go first, then the least recently checked, so every
    # board is covered over a few runs.
    state_path = ROOT / "data" / "board_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    priority = [p.lower() for p in cfg["run"].get("priority_companies", [])]

    def slow_rank(b):
        st = state.get(board_key(b), {})
        name = (b.get("company") or "").lower()
        urgent = any(p in name for p in priority) or st.get("fits", 0) > 0
        return (0 if urgent else 1, st.get("last_ok", ""))

    fast = [b for b in boards if b["ats"] not in SLOW_ATS]
    slow = sorted((b for b in boards if b["ats"] in SLOW_ATS), key=slow_rank)
    budget = float(os.environ.get("JOBRADAR_SLOW_MINUTES") or cfg["run"].get("slow_minutes", 0)) * 60
    slow_deadline = time.monotonic() + budget if budget else float("inf")

    def fetch_slow(b):
        if time.monotonic() > slow_deadline:
            return None  # out of time this run; picked up first next run
        return fetch_board(b)

    f = cfg["filters"]
    con = store.connect(str(ROOT / cfg["paths"]["database"]))
    started = store.now()
    fetched = kept = errors = 0
    new_jobs, ok_boards = [], set()
    err_by_ats: dict[str, list[str]] = {}

    newly_dead = set()
    skipped = 0
    fits_by_board: dict[str, int] = {}
    fast_pool = ThreadPoolExecutor(max_workers=cfg["run"]["workers"])
    slow_pool = ThreadPoolExecutor(max_workers=cfg["run"].get("slow_workers", 3))
    with fast_pool, slow_pool:
        futs = {slow_pool.submit(fetch_slow, b): b for b in slow}
        futs.update({fast_pool.submit(fetch_board, b): b for b in fast})
        for i, fut in enumerate(as_completed(futs), 1):
            b = futs[fut]
            try:
                jobs = fut.result()
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    newly_dead.add(board_key(b))  # board no longer exists; skip it from now on
                    continue
                errors += 1
                msg = f"{type(e).__name__}: {str(e)[:160]}"
                err_by_ats.setdefault(b["ats"], []).append(f'{b.get("company")}: {msg}')
                continue
            except Exception as e:  # one broken board never stops the scan
                errors += 1
                msg = f"{type(e).__name__}: {str(e)[:160]}"
                err_by_ats.setdefault(b["ats"], []).append(f'{b.get("company")}: {msg}')
                if cfg["run"].get("verbose"):
                    print(f'  ! {b["ats"]} {b.get("company")}: {e}', file=sys.stderr)
                continue
            if jobs is None:
                skipped += 1
                continue
            ok_boards.add(f'{b["ats"]}|{b.get("company") or b.get("slug") or b.get("tenant")}')
            fits_by_board[board_key(b)] = 0
            fetched += len(jobs)
            for job in jobs:
                tags = classify(job)
                if not tags or tags["category"] not in f["categories"] or tags["kind"] not in f["kinds"]:
                    continue
                if f["us_only"] and not tags["us"]:
                    continue
                kept += 1
                fits_by_board[board_key(b)] += 1
                if store.upsert(con, job, tags, started):
                    new_jobs.append(dict(job, **tags))
            if i % 200 == 0:
                print(f"  {i}/{len(boards)} boards, {kept} fitting roles so far")
                con.commit()

    for k, n in fits_by_board.items():
        state[k] = {"last_ok": started, "fits": n}
    state_path.parent.mkdir(exist_ok=True)
    state_path.write_text(json.dumps(state, indent=0, sort_keys=True))
    if skipped:
        print(f"{skipped} slow boards left for the next run (time budget reached)")
    if newly_dead:
        dead_path.parent.mkdir(exist_ok=True)
        dead_path.write_text(json.dumps(sorted(dead | newly_dead), indent=1))
        print(f"{len(newly_dead)} boards no longer exist; skipping them from now on")
    store.mark_closed(con, ok_boards, started)
    con.commit()

    # Score every open job (cheap, and keeps the TF-IDF scale consistent)
    resume = load_resume(cfg)
    rows = con.execute("SELECT uid, title, description FROM jobs WHERE active=1").fetchall()
    for r, (score, matched, missing) in zip(rows, match.score_jobs(resume, [dict(r) for r in rows])):
        store.set_score(con, r["uid"], score, matched, missing)
    scores = {r["uid"]: r["score"] for r in con.execute("SELECT uid, score FROM jobs WHERE active=1")}
    for j in new_jobs:
        j["score"] = scores.get(j["uid"], 0)

    try:
        playbook.auto(con, cfg, resume)
    except Exception as e:
        print("playbooks skipped:", e, file=sys.stderr)

    con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?)",
                (started, store.now(), len(boards), errors, fetched, kept, len(new_jobs)))
    con.commit()
    shown = dashboard.render(con, str(ROOT / cfg["paths"]["dashboard"]), len(boards), cfg)
    if err_by_ats:
        totals = {}
        for bd in boards:
            totals[bd["ats"]] = totals.get(bd["ats"], 0) + 1
        print("errors by job system:")
        for ats, errs in sorted(err_by_ats.items(), key=lambda kv: -len(kv[1])):
            print(f"  {ats}: {len(errs)}/{totals.get(ats, 0)} failed")
            kinds = {}
            for e in errs:
                k = e.split(": ", 1)[1][:90]
                kinds[k] = kinds.get(k, 0) + 1
            for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])[:4]:
                print(f"     {n} x {k}")
    print(f"boards {len(boards) - skipped} | errors {errors} | postings {fetched} | fitting {kept} | new {len(new_jobs)} | on dashboard {shown}")

    if not args.no_email:
        a = cfg["alerts"]
        wanted = set(a.get("terms", []))
        alert = [j for j in new_jobs if j["score"] >= a["min_score"]
                 and (not wanted or not j["terms"] or wanted & set(j["terms"]))]
        for name, fn in (("email", lambda: send_digest(cfg, alert)), ("push", lambda: notify.push(alert))):
            try:
                fn()
            except Exception as e:
                print(f"{name} alert failed:", e, file=sys.stderr)


if __name__ == "__main__":
    main()
