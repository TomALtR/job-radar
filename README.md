# 🎯 Daily QA Job Scanner & CV Doctor for Windows PC

Automated daily job aggregator, application tracker, and intelligent CV alignment engine tailored for **Thong Hoang Trinh** (Junior-Mid Quality Engineer / Test Automation / SDET).

---

## 🚀 Key Features

### 1. Multi-Platform Job Harvesting (21+ Sources)
- **Vietnam (HCMC)**: ITViec, LinkedIn VN, Indeed Vietnam, Glassdoor VN, plus Good Jobs (TopCV, VietnamWorks, TopDev, CareerViet, Glints, JobsGo...).
- **International Remote**: RemoteOK, Jobicy, Himalayas, We Work Remotely, LinkedIn Worldwide.
- **Freelance & Contracts**: Freelancer.com active projects API + curated 1-click Upwork search.

### 2. CV-Powered Smart Matching
- Calculates Match % based on your specific CV skills (`profile.yaml`), domain bonuses (Telecom, Security, Gaming), and detects your growth gaps (Playwright, Docker, etc.).
- Filters out Senior / Lead / Manager and internships.
- Marks newly posted jobs as `✨ NEW` and tracks seen jobs in local SQLite (`data/jobs.db`).

### 3. Application Review & Triage System (Browser Dashboard)
- Track your entire pipeline: `✨ New` ➔ `⭐ Shortlisted` ➔ `📬 Applied` ➔ `💼 Interviewing` ➔ `🎉 Offer` ➔ `🚫 Skipped`.
- Real-time persistence to local SQLite `data/jobs.db` via local web server (`server.py`).
- Automatic offline fallback to `localStorage` when viewing static `reports/latest.html`.
- Add private personal notes to any job card (e.g., recruiter contact, interview date).
- **Follow-up Reminder**: Automatically alerts you if an application has been in `Applied` status for $>7$ days.

### 4. 🩺 "CV Doctor" Tailoring Engine
For every single discovered job, the engine generates an actionable alignment plan derived from your actual experience in `cv/cv.tex`:
- 🎯 **Tailored Professional Summary**: 2-3 customized sentences targeting the specific role, tech stack, and industry to lead with at the top of your CV.
- 🏆 **Top CV Bullets to Prioritize**: The top 3-4 exact achievement bullets from your US Telecom Client, US Cybersecurity Client, and Nexon Networks experience, ranked and ordered for this job.
- 🔑 **ATS Keyword Checklist**: High-impact keywords from the job description matched against your CV + recommended terms to weave in.
- 🛡️ **Skill Gap Mitigations**: Concrete talking points and interview answers to confidently bridge gaps (e.g., how your Python Selenium POM foundation transfers immediately to Playwright/Cypress).
- 📋 **Pre-Apply Sanity Checklist**: Automated checks on required years vs your 2+ years, English fluency, and location eligibility.
- ✉️ **1-Click Recruiter Intro Note**: Polished 120-word personalized outreach message ready to send on LinkedIn or in cover letters.

---

## 📁 Project Structure

```
d:\job_scanner\
├── profile.yaml            # Candidate profile: skills, weights, filters (edit anytime)
├── config.yaml             # Runtime config: sources, keywords, HTTP, schedule
├── main.py                 # Core scanner orchestrator
├── server.py               # Local Flask web app for triage & CV Doctor
├── run_dashboard.bat       # Double-click to open Review Dashboard in browser
├── run_manual.bat          # Double-click to run full scan right now + launch dashboard
├── run_daily.bat           # Headless batch file invoked by Windows Task Scheduler
├── install_schedule.ps1    # PowerShell script to register 08:00 AM daily task
├── templates\
│   └── dashboard.html      # Modern dark-mode review dashboard with CV Doctor modal
├── cv\
│   └── cv.tex              # Your LaTeX CV source
├── scanner\
│   ├── cv_doctor.py        # Tailored CV fix & alignment engine
│   ├── models.py           # Job dataclass & normalization
│   ├── filters.py          # Seniority, QA title, and location filters
│   ├── scoring.py          # Skill scoring & matching engine
│   ├── dedupe.py           # Two-stage deduplication (exact URL + fuzzy company/title)
│   ├── storage.py          # SQLite database storage (jobs.db) with triage mechanics
│   ├── sources\            # Modular collectors for all job boards
│   │   ├── itviec_direct.py# Direct lightweight ITViec scraper (zero Docker needed)
│   │   ├── jobspy_src.py   # LinkedIn, Indeed VN, Glassdoor VN
│   │   ├── remote.py       # RemoteOK, Jobicy, Himalayas, WWR
│   │   ├── freelance.py    # Freelancer.com
│   │   └── goodjobs.py     # Good Jobs Docker container client
│   └── report\
│       ├── excel.py        # Styled openpyxl workbook generator
│       ├── html.py         # Standalone HTML report generator with CV Doctor
│       └── notify.py       # Windows Toast notification via winotify
├── data\
│   └── jobs.db             # SQLite database storing jobs, triage status & notes
├── reports\                # Daily output reports (.xlsx, .html, .csv)
│   └── latest.html         # Always up-to-date HTML report
└── logs\                   # Execution and runner logs
```

---

## 🛠️ How to Use

### 1. Open the Interactive Review Dashboard Anytime
Double-click [run_dashboard.bat](file:///d:/job_scanner/run_dashboard.bat).  
It starts the local dashboard server on `http://127.0.0.1:5000` and automatically opens your default browser. Here you can:
- Review jobs by status (`New`, `Shortlisted`, `Applied`, `Interviewing`, etc.)
- Click **"🩺 CV Fix & Advice"** on any job to copy your tailored summary and bullets
- Add personal notes or update application statuses
- Click **"🔄 Scan Now"** to trigger a background scan on demand

### 2. Run an On-Demand Scan
Double-click [run_manual.bat](file:///d:/job_scanner/run_manual.bat).  
Runs the full scraper across all 21+ sources, updates `jobs.db`, generates reports, and pops open the dashboard.

### 3. Automated Daily Morning Schedule
Registered in Windows Task Scheduler:
- **Task Name**: `DailyQAJobScanner`
- **Schedule**: Every day at **08:00 AM**
- **Wakeup Handling**: `StartWhenAvailable = True` (if PC was sleeping or powered off at 8:00 AM, runs automatically upon waking up).
- **Notification**: Displays a native Windows Toast notification linking directly to the day's digest.
