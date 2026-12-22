# Job Scout Agent

> **24/7 human-in-the-loop remote job discovery, qualification filtering, resume tailoring, and Discord alerting agent** built for **Lead SDET / QA Lead** opportunities.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Gemini API](https://img.shields.io/badge/LLM-Gemini%20API-4285F4?logo=google&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/Scheduler-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)
![Discord](https://img.shields.io/badge/Alerts-Discord%20Webhook-5865F2?logo=discord&logoColor=white)

---

## Overview

Finding truly **India-eligible, fully remote Lead SDET / QA Lead** roles without wading through US-only listings, night-shift mandates, or pure development roles takes hours every week.

**Job Scout Agent** automates the repetitive 90% of the search:
1. Discovers new openings from public remote job feeds and 15 ATS platforms.
2. Deduplicates listings in a persistent **SQLite** database.
3. Filters strictly against **5 mandatory eligibility criteria** using deterministic rules + the **Gemini API**.
4. Generates a **job-tailored DOCX + PDF resume** and quick-apply notes grounded strictly in your verified profile.
5. Sends a rich **Discord alert** with match score, eligibility checklist, direct application link, and resume attachments so you can review and apply directly.

> **Human-in-the-loop by design:** Uses only sanctioned public APIs/feeds (no scraping behind logins, no CAPTCHA bypassing, and no automated stealth applying).

---

## Architecture

```mermaid
flowchart LR
    A["GitHub Actions / Task Scheduler"] --> B["Collectors\n(Public Feeds + SerpAPI ATS)"]
    B --> C["Normalizer & SQLite Dedup\n(data/jobs.db)"]
    C --> D["Stage 1: Deterministic\nHard Gate"]
    D -->|Reject| E["Record Reason"]
    D -->|Pass| F["Stage 2: Gemini API\n5-Check Evaluator"]
    F -->|Reject| E
    F -->|Match| G["Resume Tailor & Fact-Checker\n(DOCX + PDF + Notes)"]
    G --> H["Discord Webhook Alert\n+ Attachments"]
    H --> I["Manual Review & Apply\nin Microsoft Edge"]
```

---

## Key Features

### 1. Multi-Source Job Discovery
- **Zero-key public feeds (every 30 min, 0 API credits):**
  - Remotive API (`qa` + `SDET`)
  - Arbeitnow API (remote listings)
  - RemoteOK JSON API
  - Optional direct **Greenhouse**, **Lever**, and **Ashby** company board tokens in `config.yaml`
- **Google Boolean ATS Search (daily at 09:00 AM IST via SerpAPI or Google CSE):**
  - Scans 15+ ATS platforms: `myworkdayjobs.com`, `greenhouse.io`, `icims.com`, `taleo.net`, `lever.co`, `smartrecruiters.com`, `jobvite.com`, `workforcenow.adp.com`, `successfactors.com`, `brassring.com`, `jazzhr.com`, `breezy.hr`, `jobdiva.com`, `bullhorn.com`, `bamboohr.com`, `jobs.ashbyhq.com`, and `wellfound.com`.

### 2. Strict 5-Check Eligibility Filter
Every candidate role must pass **all 5 mandatory checks**:
1. **QA-Focused:** SDET / QA Lead / Test Automation (rejects pure dev, DevOps, and SRE roles).
2. **Experience Match:** ~6–11 years (targeted around **8+ years**).
3. **Fully Remote:** 100% remote (rejects hybrid, onsite, and relocation-required roles).
4. **India-Eligible / No Visa Restriction:** Rejects `US only`, `UK only`, `EU only`, and foreign work-authorization clauses. Region-locked locations (e.g. `Germany`, `Remote - USA`, `EMEA`) are dropped, while `Global`, `Worldwide`, `Anywhere` and `APAC/India` locations are kept for Gemini to judge.
5. **IST Timezone Window:** Compatible with **5:00 AM – 11:00 PM IST** (rejects `EST`/`PST` core hours and night-shift mandates).

### 3. Fact-Checked Resume Tailoring (`DOCX` + `PDF`)
- Uses **Gemini API** (`gemini-3.5-flash-lite`) to reorder and emphasize the most relevant summary bullets, skills, and achievements from `profile/master_profile.json`.
- Built-in **sanitizer & accuracy validator** enforces personal rules before rendering:
  - Always preserves exact spelling (`Tamil`, never `Tamizh`).
  - Never invents metrics, employers, dates, or tools.
  - Preserves verified role/project attributions and constraints.
- Outputs to `output/<YYYY-MM-DD>/<company>_<role>/`:
  - `resume_tailored.docx` (via `python-docx`)
  - `resume_tailored.pdf` (via pure-Python `reportlab`)
  - `quick_apply_notes.md` (tailored cover note, talking points, and screening answers)

### 4. Rich Discord Alerts
- Posts an embed containing the **5-check pass summary**, **match score**, **source**, **matched/missing skills**, **caveats**, **quick cover note**, and **direct application link**.
- Attaches **`resume_tailored.pdf`**, **`resume_tailored.docx`**, and **`quick_apply_notes.md`**.
- The embed title links to the job's application page; apply there manually with the attached resume.
- The footer shows a short **Job ID**.
- A **daily heartbeat** (09:00 IST run) posts a one-line summary even when nothing matches.

### 5. Application Tracking
- Mark a job after you act on it: **Actions → Run workflow**, set `mark_job_id` (Job ID from the Discord footer) and `mark_status` (`applied`, `skipped`, `interview`, `rejected`). Locally: `python main.py --mark <id> --status applied` (updates your local database only).
- Each run uploads `output/` as an Actions artifact (kept 7 days). Note: on a public repo any GitHub user can download artifacts.

### 6. Diagnostics
- Gemini calls retry on transient errors (429/5xx) with backoff.
- Logs list every `Rejected (score)` job from Gemini, every `Prefilter rejected` job with its reason, and a `Prefilter rejections by reason` summary. Find them in **Actions → run → Run Job Scout Agent**.

---

## Project Structure

```text
job-scout-agent/
├── .github/workflows/
│   └── job_scout.yml          # 24/7 cloud schedule (every 30m public + daily Google ATS)
├── collectors/
│   ├── __init__.py            # JobPosting schema & URL canonicalization
│   ├── public_boards.py       # Remotive, Arbeitnow, RemoteOK, Greenhouse/Lever/Ashby
│   └── google_search.py       # SerpAPI & Google Custom Search JSON API collectors
├── pipeline/
│   ├── storage.py             # SQLite deduplication & status tracker
│   ├── filters.py             # Deterministic hard gate + Gemini 5-check evaluator
│   └── gemini_client.py       # Google GenAI SDK wrapper
├── tailor/
│   └── resume_tailor.py       # Gemini tailoring, fact-checker, DOCX/PDF renderers
├── notify/
│   └── discord_notifier.py    # Discord webhook embed + file attachment sender
├── profile/
│   └── master_profile.json    # Single source of truth for verified career data
├── scripts/
│   └── register_task.ps1      # Optional local Windows Task Scheduler setup
├── tests/
│   ├── test_filters.py
│   ├── test_notify.py
│   ├── test_storage.py
│   └── test_tailor.py
├── config.yaml                # Search queries, ATS sites, eligibility & schedule settings
├── main.py                    # CLI entry point (--once, --dry-run, --source, --heartbeat, --mark)
├── requirements.txt
└── .env.example
```

---

## Option A: Run 24/7 on GitHub Actions (Recommended)

Runs in the cloud even when your laptop is off.

| Schedule | Cron (UTC) | Source | API Credits |
|---|---|---|---|
| Every 30 minutes | `*/30 * * * *` | `--source public` | **0 / day** |
| Daily at 09:00 AM IST | `30 3 * * *` | `--source google --heartbeat` | **4 SerpAPI searches / day** (~120/month; free plan allows 250/month) |

"0 / day" means **0 SerpAPI searches**: the public feeds are free APIs. Manual `google`/`all` runs also use 4 searches each. A hard cap is set by `max_serpapi_queries_per_run` in `config.yaml`. Public repos get unlimited Actions minutes; a private repo's free 2,000 min/month may not cover a 30-minute schedule.

**Setup:**
1. Push this repository to GitHub (a **public** repo gives unlimited Actions minutes; scheduled workflows pause after 60 days of repo inactivity, so re-enable if needed).
2. Go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `GEMINI_API_KEY`
   - `DISCORD_WEBHOOK_URL`
   - `SERPAPI_KEY` *(optional — or use `GOOGLE_CSE_KEY` + `GOOGLE_CSE_CX`)*
3. Open the **Actions** tab and trigger **Job Scout Agent → Run workflow** to verify.

Deduplication state (`data/jobs.db`) persists automatically across runs using `actions/cache`.

---

## Option B: Run Locally (Windows)

> GitHub Actions (Option A) is the primary scheduler. Only register the local scheduled tasks if you are *not* using Actions, otherwise you'll get duplicate runs. The daily 09:00 IST run also posts a one-line Discord heartbeat (`--heartbeat`).

```powershell
# 1. Create virtualenv & install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure environment variables
Copy-Item .env.example .env
# Fill in GEMINI_API_KEY, DISCORD_WEBHOOK_URL, and optional SERPAPI_KEY

# 3. Run unit tests
python -m pytest tests/ -v

# 4. Run a dry-run (no LLM calls, no Discord messages)
python main.py --once --dry-run

# 5. Run a single live cycle
python main.py --once --source all        # all | public | google

# 6. (Optional) Register local Windows Scheduled Tasks
powershell -ExecutionPolicy Bypass -File .\scripts\register_task.ps1
```

To remove local Windows Scheduled Tasks:
```powershell
Unregister-ScheduledTask -TaskName "JobScoutAgent-PublicFeeds" -Confirm:$false
Unregister-ScheduledTask -TaskName "JobScoutAgent-GoogleATS" -Confirm:$false
```

---

## Customization

- **Keywords, ATS sites, and exclusion rules:** Edit [config.yaml](config.yaml).
- **Direct company monitoring:** Add public board tokens under `search.company_boards` (`greenhouse`, `lever`, `ashby`).
- **Resume facts & accuracy guardrails:** Edit [profile/master_profile.json](profile/master_profile.json).
- **Minimum match threshold & attachments:** Adjust `notifications.discord` in [config.yaml](config.yaml).

---

## Security & Privacy
- `.env`, `data/jobs.db`, `output/`, `logs/`, and `.venv/` are excluded via `.gitignore`.
- Never commit API keys or webhook URLs.
- This repo is **public**, so `profile/master_profile.json` (contact details and career history) is public. Secrets stay in GitHub Actions secrets. Switch to a private repo (and mind the Actions minutes limit) if you want it hidden.
