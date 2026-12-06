# Data Job Market: What Postings Actually Ask For

**[Live dashboard →](https://sanakasripathirao.github.io/job-market/)** — filter by role
family, see the pay premium by skill and what changes with seniority. No JavaScript; the
tabs are CSS-only and the bars are CSS widths.

**[Portfolio write-up →](https://sanakasripathirao.github.io/#work)** · the same analysis
in one screen, next to the other two projects.

**Question:** "Data" is one job title covering several different jobs. Do the postings
actually differ in what they ask for, or does everyone want the same stack?

**Finding:** The title predicts the stack. Postings with *analyst* in the title name
**SQL (36%), Excel (29%) and Power BI (26%)** — and Python in only 17%. Postings with
*engineer* in the title invert it: **Python 70%, AWS 47%, machine learning 48%**, with
Excel at 1.8%. *Scientist* postings want **Python 88%, machine learning 76%, statistics
73%**.

![Skills by title family](output/by_family.png)

**Stack:** Python, REST API ingestion, regex feature extraction, Pandas, Matplotlib.
**Scale:** 8,000 live postings scanned from the Himalayas job API, 650 data-role postings
scored, pulled December 2026.

---

## Why this project

Most "skills demand" analyses scrape a static Kaggle CSV and count keywords. This one
pulls from a live API, so the pipeline can be re-run and the numbers refresh instead of
ageing. It is also the analysis I actually needed: which tools are worth learning first.

The honest framing up front: **this measures what postings *say*, not what gets you
hired.** A requirement listed in a posting is a filter, not a hiring decision. Treat it as
a map of the market, not a guarantee.

## Method

1. **Ingest.** The Himalayas API returns 20 postings per page with no server-side filter,
   so `src/fetch_jobs.py` pages the feed concurrently (8 workers, 400 pages, ~60 seconds)
   and keeps postings whose parent category is *Data Science* or whose title names a data
   function.
2. **Extract.** Each posting's HTML description is stripped to plain text and matched
   against a 47-entry tool dictionary using explicit regex patterns. Patterns are
   deliberately conservative — a posting has to name the tool, not imply it, or every
   frequency inflates. `R` uses word boundaries so it does not match inside other words.
3. **Compare.** Skill frequency overall, then split by title family (analyst / engineer /
   scientist), then median salary where a USD range is published.

Descriptions average ~4,200 characters, so the text is complete rather than truncated
summaries.

## Findings

### 1. The same five skills, in a different order, depending on the title

| Skill | Analyst (n=136) | Engineer (n=223) | Scientist (n=33) |
|---|---|---|---|
| SQL | **36.0%** | 47.1% | 63.6% |
| Excel | **29.4%** | 1.8% | 12.1% |
| Power BI | **25.7%** | 16.6% | 6.1% |
| Tableau | **13.2%** | 6.3% | 9.1% |
| Statistics | 20.6% | 8.5% | **72.7%** |
| Python | 16.9% | **69.5%** | **87.9%** |
| Machine learning | 17.6% | **48.4%** | **75.8%** |
| AWS | 5.1% | **47.1%** | 15.2% |

Two things follow. First, **Python is not the analyst skill it is often sold as** — in
analyst-titled postings it appears less often than Excel or Power BI. Second, the
"data" market is really three markets with different entry points, and applying to all
three with one resume is why so many applications go nowhere.

### 2. Overall demand

| Skill | % of 650 postings |
|---|---|
| Communication | 54.9% |
| Python | 45.1% |
| SQL | 42.3% |
| Stakeholders | 40.6% |
| Machine learning | 30.0% |
| AWS | 23.2% |
| Azure | 22.9% |
| Power BI | 20.2% |
| Data modeling | 18.0% |
| Databricks | 17.2% |

The two most-named "skills" are soft: communication and stakeholder management. That is
not noise — it is the most consistent signal in the dataset.

### 3. What the tools pay

Median annual salary among the 174 postings with a published USD range: **$136,250**.

| Skill named | Median with | Median without | Difference |
|---|---|---|---|
| Machine learning | $160,232 | $121,250 | **+32.2%** |
| Python | $148,500 | $115,000 | **+29.1%** |
| AWS | $150,000 | $126,000 | +19.0% |
| SQL | $139,825 | $125,312 | +11.6% |
| Dashboards | $120,000 | $139,650 | **−14.1%** |

![Salary premium by skill](output/salary_premium.png)

**Read this carefully.** These are associations, not returns on learning a tool. Postings
that mention machine learning are *senior* postings, so the premium mostly reflects
seniority and company type. "Dashboards" showing a negative premium is the clearest tell:
it marks analyst roles, which pay less than engineering roles in this sample. Learning
Tableau does not make you poorer; being in an analyst role does.

## Honest limitations

1. **One board, one moment.** Himalayas is remote-first and skews US/Europe. This is not
   the Indian job market and not the on-site market. A December 2026 snapshot.
2. **Only 9 postings are tagged Intern.** This cannot answer "what do internships require"
   directly — the title-family split is the closest proxy, and it is a proxy.
3. **"Analyst" includes business, operations and financial analysts**, who legitimately do
   not need SQL. That is why SQL sits at 36% rather than 90%: the family is broader than
   "data analyst".
4. **Regex counts mentions, not requirements.** A posting that says "you will not need
   Python" counts as a Python mention. Volume is large enough that this noise is roughly
   constant, but absolute percentages should be read as indicative.
5. **Salary coverage is 27%** (174 of 650) and USD-only. Postings without a published range
   are systematically different — often smaller companies — so the medians are biased
   toward employers who advertise pay.
6. **No seniority control** in the premium table. See the caveat above.

## Files

```
src/fetch_jobs.py          concurrent API pull -> data/raw/jobs.jsonl
src/analyze.py             text extraction, frequency, family split, salary, charts
output/skill_frequency.csv overall demand per tool
output/family_profile.csv  demand split by title family
output/salary_premium.csv  median pay with vs without each skill
output/cooccurrence.csv    which tools appear together
output/summary.json        every headline number, machine-readable
output/*.png               charts used above
```

## Run

```bash
pip install pandas matplotlib
python src/fetch_jobs.py 400   # ~60s, writes data/raw/jobs.jsonl
python src/analyze.py          # writes CSVs + charts
```

Raw postings are gitignored; both scripts rebuild them.

## What I would do next

- Split "analyst" into data / business / financial analyst, which is the obvious confound.
- Add a seniority control to the salary comparison (match on seniority, then compare).
- Pull a second board and check whether the family pattern replicates.

## Data source

Himalayas job board API (`himalayas.app/jobs/api`), public and unauthenticated.
