# Job Radar

A free, personal internship finder. It watches about 3,800 company career boards directly
(Greenhouse, Lever, Ashby, Workday, SmartRecruiters, plus JPMorgan's Oracle site and Netflix's
Eightfold site), keeps undergrad internships, co-ops, and research roles in data science, analytics,
ML/AI, and software engineering, scores each one against your resume, and alerts your phone
when something good opens.

## What you get

- Fresh roles pulled from each company's own board every 2 hours, so you often see them before LinkedIn does
- A tag for each role: type (Internship / Co-op / Research), category, and term (Spring 2027, Winter 2027, ...)
- A resume match score plus the skills you have and the ones you're missing
- An AI playbook for each top match: why you fit, gaps with fixes, tailored resume bullets, ATS keywords,
  likely interview questions, and a ready-to-send outreach note
- One-tap links to UTD alumni, university recruiters, the hiring team, current interns, and interview reports
- Instant push alerts to your phone (ntfy), plus an optional email digest
- An application tracker (Saved, Applied, OA, Interview, Offer) with CSV export

## Setup (about 15 minutes, all free)

1. **Create a repo.** On GitHub, create a new **public** repository called `jobradar` and upload
   all of these files. Public repos get unlimited free Actions minutes and free Pages hosting.
   Your resume never goes in the repo; it lives in a secret.
2. **Turn on Pages.** Go to Settings > Pages > Build and deployment > Source and choose **GitHub Actions**.
3. **Allow the bot to save results.** Go to Settings > Actions > General > Workflow permissions and
   choose **Read and write**.
4. **Add secrets.** Go to Settings > Secrets and variables > Actions > New repository secret:

   | Secret | What to put | Needed? |
   |---|---|---|
   | `RESUME_TEXT` | Your resume pasted as plain text | Yes |
   | `NTFY_TOPIC` | A hard-to-guess name like `sal-radar-8k3f2q`. Install the ntfy app and subscribe to the same name | For phone alerts |
   | `LLM_API_KEY` | A free API key from Google AI Studio (aistudio.google.com) | For AI playbooks |
   | `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` | Gmail address, a Gmail *app password*, and where to send | Optional email digest |

5. **Run it.** Go to Actions > scan > Run workflow. The first run builds the company list and takes
   longer. After that it runs on its own every 2 hours.
6. **Open your dashboard** at `https://YOUR-USERNAME.github.io/jobradar/` and add it to your phone's home screen.

## Tuning

Everything lives in `config.toml`: which categories and types to keep, the US-only filter, the alert
threshold, the terms you care about, and the LLM model. To use Groq instead of Gemini, change
`base_url` and `model` (examples are in the file).

**Add a company** that isn't covered: add it to `companies_extra.json`. For Greenhouse, Lever, Ashby, or
SmartRecruiters you only need the slug from the careers URL, e.g.
`{"ats": "greenhouse", "slug": "stripe", "company": "Stripe"}`. For Workday, copy the tenant, wd number,
and site from a URL like `capitalone.wd12.myworkdayjobs.com/Capital_One`.

**Get a playbook on demand** for any job (run locally with `LLM_API_KEY` set):
`python -m jobradar.playbook --uid "<uid>"` or `--top 10` for your 10 best matches.

## Run locally instead

```
pip install -r requirements.txt
copy your resume into this folder as resume.pdf (or resume.txt)
python -m jobradar.run --limit 100      # quick test on 100 boards
python -m jobradar.run                  # full scan
open docs/index.html
python tests/test_pipeline.py           # offline test, no network needed
```

## Notes

- **Privacy.** The dashboard URL is unlisted but public, and AI playbooks include bullets drawn from your
  resume. If that bothers you, set `LLM_API_KEY` only on your laptop and generate playbooks locally.
- **Your tracker** is saved in your browser, so use the same browser on your phone each time, or export the CSV.
- **Contacts** are search links, not scraped profiles. Scraping LinkedIn breaks its terms and gets accounts banned.
- **Coverage.** The company list comes from SimplifyJobs' public data and refreshes every Monday.
  Each company's jobs are always fetched from its own board.
