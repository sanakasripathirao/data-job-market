"""
Turn the raw job postings into a skills-demand analysis.

Every number in the README comes from this script. It does three things:
  1. strips the HTML descriptions down to plain text,
  2. flags which tools each posting asks for, using explicit regex patterns,
  3. compares demand and pay across those flags.

Run:  python src/analyze.py
Out:  output/*.csv, output/*.png, output/summary.json
"""
from __future__ import annotations

import html
import json
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "jobs.jsonl"
OUT = ROOT / "output"

NAVY = "#1F3B57"
ACCENT = "#C8553D"
GREY = "#8A9BA8"

plt.rcParams.update(
    {
        "figure.dpi": 140,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "font.size": 9,
    }
)

# ---------------------------------------------------------------------------
# Skill dictionary. Patterns are deliberately conservative: a posting has to
# name the tool, not merely imply it, or frequency counts inflate.
# ---------------------------------------------------------------------------
SKILLS: dict[str, str] = {
    "SQL": r"\bsql\b",
    "Python": r"\bpython\b",
    "Excel": r"\bexcel\b",
    "Tableau": r"\btableau\b",
    "Power BI": r"\bpower\s?bi\b",
    "Looker": r"\blooker\b",
    "dbt": r"\bdbt\b",
    "Snowflake": r"\bsnowflake\b",
    "BigQuery": r"\bbigquery\b",
    "Redshift": r"\bredshift\b",
    "Databricks": r"\bdatabricks\b",
    "Spark": r"\bspark\b",
    "Airflow": r"\bairflow\b",
    "AWS": r"\baws\b|\bamazon web services\b",
    "GCP": r"\bgcp\b|\bgoogle cloud\b",
    "Azure": r"\bazure\b",
    "Pandas": r"\bpandas\b",
    "NumPy": r"\bnumpy\b",
    "scikit-learn": r"\bscikit[- ]?learn\b|\bsklearn\b",
    "TensorFlow": r"\btensorflow\b",
    "PyTorch": r"\bpytorch\b",
    "R": r"(?<![A-Za-z0-9_])R(?![A-Za-z0-9_])",
    "Statistics": r"\bstatistic",
    "A/B testing": r"\ba/?b test|\bexperimentation\b",
    "Machine learning": r"\bmachine learning\b|\bML\b",
    "ETL": r"\betl\b|\belt\b",
    "Data modeling": r"\bdata model",
    "Data warehouse": r"\bdata warehouse\b|\bwarehouse\b",
    "Git": r"\bgit\b|\bgithub\b",
    "Docker": r"\bdocker\b",
    "Kubernetes": r"\bkubernetes\b",
    "Java": r"\bjava\b",
    "Scala": r"\bscala\b",
    "JavaScript": r"\bjavascript\b",
    "REST API": r"\brest\b|\bapi\b",
    "Jupyter": r"\bjupyter\b",
    "dashboards": r"\bdashboard",
    "stakeholders": r"\bstakeholder",
    "communication": r"\bcommunicat",
    "SQL Server": r"\bsql server\b",
    "PostgreSQL": r"\bpostgres",
    "MongoDB": r"\bmongo",
    "Kafka": r"\bkafka\b",
    "Salesforce": r"\bsalesforce\b",
    "SAS": r"\bsas\b",
    "MATLAB": r"\bmatlab\b",
    "VBA": r"\bvba\b",
}

COMPILED = {name: re.compile(pat, re.IGNORECASE) for name, pat in SKILLS.items()}

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def html_to_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(TAG_RE.sub(" ", raw))
    return WS_RE.sub(" ", text).strip()


def annual_usd(job: dict) -> float | None:
    """Midpoint salary, annualised, USD only. Mixed currencies are not converted."""
    lo, hi = job.get("minSalary"), job.get("maxSalary")
    if lo is None or hi is None:
        return None
    if (job.get("currency") or "").upper() != "USD":
        return None
    mid = (float(lo) + float(hi)) / 2
    period = (job.get("salaryPeriod") or "").lower()
    factor = {"yearly": 1, "annual": 1, "monthly": 12, "hourly": 2080}.get(period)
    if factor is None:
        return None
    value = mid * factor
    # Sanity gate: drop obvious data-entry errors (e.g. hourly rate entered as yearly).
    if value < 20_000 or value > 800_000:
        return None
    return value


def load_jobs() -> list[dict]:
    if not RAW.exists():
        raise SystemExit(f"{RAW} not found - run src/fetch_jobs.py first")
    jobs = []
    with RAW.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                jobs.append(json.loads(line))
    return jobs


# The fetch keeps a deliberately broad net. This is the strict rule the analysis
# actually uses: a posting counts as a data role if it sits under the Data Science
# parent category or its title names a data function. Keyword matches inside the
# description are NOT enough - that is what let "Founding Software Engineer" in.
DATA_PARENT = "data science"
DATA_TITLE_RX = re.compile(
    r"\b("
    r"data (analyst|scientist|engineer|architect|science|analytics)"
    r"|analytics (engineer|manager|lead|specialist|analyst)"
    r"|business intelligence"
    r"|bi (analyst|developer)"
    r"|machine learning"
    r"|ml (engineer|scientist)"
    r"|product analyst"
    r"|insights analyst"
    r"|quantitative analyst"
    r")\b",
    re.IGNORECASE,
)


def is_data_role(job: dict) -> bool:
    parents = {str(p).lower() for p in (job.get("parentCategories") or [])}
    if DATA_PARENT in parents:
        return True
    return bool(DATA_TITLE_RX.search(job.get("title") or ""))


def build_frame(jobs: list[dict]) -> pd.DataFrame:
    rows = []
    for job in jobs:
        text = f"{job.get('title', '')} {html_to_text(job.get('description', ''))}"
        title_l = (job.get("title") or "").lower()
        if "analyst" in title_l:
            family = "analyst"
        elif "scientist" in title_l:
            family = "scientist"
        elif "engineer" in title_l or "architect" in title_l:
            family = "engineer"
        else:
            family = "other"
        row = {
            "title": job.get("title", ""),
            "company": job.get("companyName", ""),
            "family": family,
            "employment_type": job.get("employmentType") or "Unknown",
            "seniority": ", ".join(job.get("seniority") or []) or "Unspecified",
            "salary_usd": annual_usd(job),
            "pub_date": job.get("pubDate"),
            "text_len": len(text),
        }
        for name, rx in COMPILED.items():
            row[name] = bool(rx.search(text))
        rows.append(row)
    return pd.DataFrame(rows)


def family_profile(df: pd.DataFrame, skills: list[str], min_n: int = 15) -> pd.DataFrame:
    """Share of postings naming each skill, split by title family."""
    rows = []
    for fam, sub in df.groupby("family"):
        if len(sub) < min_n or fam == "other":
            continue
        row = {"family": fam, "postings": len(sub)}
        for skill in skills:
            row[skill] = round(100 * sub[skill].mean(), 1)
        rows.append(row)
    return pd.DataFrame(rows).sort_values("postings", ascending=False)


def skill_frequency(df: pd.DataFrame) -> pd.DataFrame:
    n = len(df)
    rows = [
        {
            "skill": name,
            "postings": int(df[name].sum()),
            "pct_of_postings": round(100 * df[name].mean(), 1),
        }
        for name in SKILLS
    ]
    out = pd.DataFrame(rows).sort_values("postings", ascending=False).reset_index(drop=True)
    out.insert(0, "rank", out.index + 1)
    return out


def salary_premium(df: pd.DataFrame, min_group: int = 25) -> pd.DataFrame:
    paid = df[df["salary_usd"].notna()]
    base_median = paid["salary_usd"].median()
    rows = []
    for name in SKILLS:
        with_skill = paid[paid[name]]["salary_usd"]
        without = paid[~paid[name]]["salary_usd"]
        if len(with_skill) < min_group or len(without) < min_group:
            continue
        m_with, m_without = with_skill.median(), without.median()
        rows.append(
            {
                "skill": name,
                "n_with": len(with_skill),
                "n_without": len(without),
                "median_with_usd": round(m_with),
                "median_without_usd": round(m_without),
                "premium_pct": round(100 * (m_with - m_without) / m_without, 1),
            }
        )
    out = pd.DataFrame(rows).sort_values("premium_pct", ascending=False).reset_index(drop=True)
    return out, base_median, len(paid)


def seniority_profile(df: pd.DataFrame) -> pd.DataFrame:
    """Share of postings per seniority that name each of the top skills."""
    top = skill_frequency(df).head(12)["skill"].tolist()
    grouped = df.groupby("seniority")
    rows = []
    for level, sub in grouped:
        if len(sub) < 20:
            continue
        row = {"seniority": level, "postings": len(sub)}
        for skill in top:
            row[skill] = round(100 * sub[skill].mean(), 1)
        rows.append(row)
    return pd.DataFrame(rows).sort_values("postings", ascending=False)


def cooccurrence(df: pd.DataFrame, top_n: int = 12) -> pd.DataFrame:
    top = skill_frequency(df).head(top_n)["skill"].tolist()
    matrix = pd.DataFrame(index=top, columns=top, dtype=float)
    for a in top:
        for b in top:
            both = (df[a] & df[b]).sum()
            matrix.loc[a, b] = round(100 * both / len(df), 1)
    return matrix


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def chart_top_skills(freq: pd.DataFrame, n: int = 20) -> None:
    top = freq.head(n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.0, 5.4))
    ax.barh(top["skill"], top["pct_of_postings"], color=NAVY)
    for i, v in enumerate(top["pct_of_postings"]):
        ax.text(v + 0.6, i, f"{v:.1f}%", va="center", fontsize=7.5)
    ax.set_xlabel("% of data-role postings that name the tool")
    ax.set_title(f"Most-requested skills across {len(freq)} tracked tools")
    ax.set_xlim(0, top["pct_of_postings"].max() * 1.15)
    fig.tight_layout()
    fig.savefig(OUT / "top_skills.png")
    plt.close(fig)


def chart_premium(prem: pd.DataFrame, n: int = 12) -> None:
    top = prem.head(n).iloc[::-1]
    colors = [ACCENT if v > 0 else GREY for v in top["premium_pct"]]
    fig, ax = plt.subplots(figsize=(7.0, 4.4))
    ax.barh(top["skill"], top["premium_pct"], color=colors)
    ax.axvline(0, color="#333", lw=0.8)
    for i, v in enumerate(top["premium_pct"]):
        ax.text(v + (1.2 if v >= 0 else -1.2), i, f"{v:+.1f}%", va="center",
                ha="left" if v >= 0 else "right", fontsize=7.5)
    ax.set_xlabel("Median salary difference vs postings without the skill")
    ax.set_title("Salary premium by skill (USD postings only)")
    ax.margins(x=0.18)
    fig.tight_layout()
    fig.savefig(OUT / "salary_premium.png")
    plt.close(fig)


def chart_cooccurrence(matrix: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.0, 6.0))
    im = ax.imshow(matrix.values.astype(float), cmap="Blues")
    ax.set_xticks(range(len(matrix.columns)))
    ax.set_yticks(range(len(matrix.index)))
    ax.set_xticklabels(matrix.columns, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(matrix.index, fontsize=8)
    for i in range(len(matrix.index)):
        for j in range(len(matrix.columns)):
            val = matrix.values[i, j]
            ax.text(j, i, f"{val:.0f}", ha="center", va="center", fontsize=6.5,
                    color="white" if val > matrix.values.max() * 0.55 else "#222")
    ax.set_title("% of postings naming both skills")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(OUT / "cooccurrence.png")
    plt.close(fig)


def chart_by_family(profile: pd.DataFrame) -> None:
    """Grouped bars: the same skills, split by what the title says."""
    skills = ["SQL", "Excel", "Python", "Power BI", "Tableau", "Machine learning", "Statistics", "AWS"]
    skills = [s for s in skills if s in profile.columns]
    families = profile["family"].tolist()
    colors = {"analyst": NAVY, "engineer": ACCENT, "scientist": GREY}

    x = range(len(skills))
    width = 0.8 / max(1, len(families))
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    for i, fam in enumerate(families):
        row = profile[profile["family"] == fam].iloc[0]
        vals = [row[s] for s in skills]
        offs = [v + (i - (len(families) - 1) / 2) * width for v in x]
        ax.bar(offs, vals, width=width, label=f"{fam} (n={int(row['postings'])})",
               color=colors.get(fam, GREY))
    ax.set_xticks(list(x))
    ax.set_xticklabels(skills, rotation=25, ha="right")
    ax.set_ylabel("% of postings naming the skill")
    ax.set_title("The job title predicts the stack")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "by_family.png")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    jobs = load_jobs()
    total_loaded = len(jobs)
    jobs = [j for j in jobs if is_data_role(j)]
    df = build_frame(jobs)

    # Postings with almost no description text cannot be scored fairly.
    before = len(df)
    df = df[df["text_len"] >= 200].copy()
    dropped = before - len(df)

    freq = skill_frequency(df)
    prem, base_median, n_paid = salary_premium(df)
    senior = seniority_profile(df)
    co = cooccurrence(df)
    fam = family_profile(df, ["SQL", "Excel", "Python", "Power BI", "Tableau",
                              "Machine learning", "Statistics", "AWS", "dbt", "Snowflake"])

    freq.to_csv(OUT / "skill_frequency.csv", index=False)
    prem.to_csv(OUT / "salary_premium.csv", index=False)
    senior.to_csv(OUT / "seniority_profile.csv", index=False)
    co.to_csv(OUT / "cooccurrence.csv")
    fam.to_csv(OUT / "family_profile.csv", index=False)

    chart_top_skills(freq)
    if len(fam):
        chart_by_family(fam)
    if len(prem):
        chart_premium(prem)
    chart_cooccurrence(co)

    emp = Counter(df["employment_type"])
    summary = {
        "postings_loaded": total_loaded,
        "postings_after_role_filter": len(jobs),
        "postings_scored": len(df),
        "postings_dropped_short_text": dropped,
        "median_description_chars": int(df["text_len"].median()),
        "employment_types": dict(emp.most_common()),
        "family_counts": df["family"].value_counts().to_dict(),
        "postings_with_usd_salary": n_paid,
        "median_salary_usd": round(base_median) if n_paid else None,
        "top_skills": freq.head(10).to_dict(orient="records"),
        "seniority_counts": df["seniority"].value_counts().to_dict(),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"scored {len(df):,} postings (dropped {dropped} with <200 chars)")
    print(f"role filter: {total_loaded:,} loaded -> {len(jobs):,} data roles")
    print(f"employment types: {dict(emp.most_common())}")
    print(f"\ntop 12 skills:")
    print(freq.head(12).to_string(index=False))
    if len(fam):
        print("\nby title family (%):")
        print(fam.to_string(index=False))
    print(f"\nmedian USD salary (n={n_paid}): {base_median:,.0f}" if n_paid else "\nno salary data")
    if len(prem):
        print("\nsalary premium (top 8):")
        print(prem.head(8).to_string(index=False))
    print(f"\nwrote CSVs and charts to {OUT}")


if __name__ == "__main__":
    main()
