# UN Jobs Explorer

A free, public dashboard of open UN jobs, refreshed every week: the UN Secretariat (careers.un.org) plus agencies that run their own careers sites (WFP, UNHCR, UNDP, WHO so far).

- **Filter like a Power BI report:** work type (remote, hybrid, on site), region and country, skill area and skill, organization, grade, job network, expiry date, days left and experience.
- **Match jobs to yourself:** pick your skills and level, or upload a resume (PDF, Word or text). The resume is read inside your browser and is never uploaded or stored.
- **Job match score:** skills 60%, experience 25%, required languages 15%, capped at 60% when a must-have is missing.
- **Salary guide:** net base salary by grade from the ICSC scale (January 2026).

## How it works

| Part | File |
|---|---|
| Website (static, no server) | `docs/index.html` |
| Job data the site loads | `docs/data/jobs.json`, `meta.json` |
| Tables for Excel / Power BI | `docs/data/jobs.csv`, `job_details.csv`, `job_skills.csv` |
| Collector (Python standard library only) | `collector/collect.py` |
| Agency sources (Workday and Oracle careers sites) | `collector/agencies.py` |
| Weekly refresh | `.github/workflows/refresh.yml` (Mondays 03:00 UTC) |

The collector reads the public job list at [careers.un.org](https://careers.un.org) and the public job endpoints behind each agency's own careers page (listed in `collector/agencies.py`, with a short pause between requests), pulls education, experience, languages and skills out of each job description, and drops expired jobs.

## Run it yourself

```
python collector/collect.py
cd docs && python -m http.server 8000   # then open http://localhost:8000
```

## Keeping it up to date

- New duty stations without a country are printed by the collector; add them to `CITY` in `collect.py`.
- To add an agency, add one line to `WORKDAY` or `ORACLE` in `agencies.py`. If one agency's site is down, the collector skips it and records the error in `meta.json`.
- Update the `SAL` table in `docs/index.html` each January when ICSC publishes the new salary scale.

## Data and disclaimer

Job data comes from the UN Careers portal and each agency's own careers site; every job links back to its official posting, where applications are made. Skills, levels and match scores are estimated from keywords and are a guide only. This site is independent and not affiliated with the United Nations.
