"""Resume match scores and skill-gap analysis.

score = 65% skill coverage (share of the job's listed skills you have)
      + 35% text similarity (TF-IDF cosine, rescaled across today's jobs)
matched / missing lists double as a quick gap analysis per job.
"""
from __future__ import annotations

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

SKILLS = {
    "Python": r"\bpython\b", "SQL": r"\bsql\b|\bpostgres|\bmysql\b", "R": r"\bR\b(?![&-])",
    "Java": r"\bjava\b(?!script)", "C++": r"\bc\+\+", "C#": r"\bc#", "JavaScript": r"\bjavascript\b|\bjs\b",
    "TypeScript": r"\btypescript\b", "Go": r"\bgolang\b", "Scala": r"\bscala\b", "MATLAB": r"\bmatlab\b",
    "SAS": r"\bsas\b", "Excel": r"\bexcel\b", "Tableau": r"\btableau\b", "Power BI": r"\bpower ?bi\b",
    "Looker": r"\blooker\b", "pandas": r"\bpandas\b", "NumPy": r"\bnumpy\b", "scikit-learn": r"\bscikit|\bsklearn\b",
    "PyTorch": r"\bpytorch\b", "TensorFlow": r"\btensorflow\b|\bkeras\b", "Spark": r"\bspark\b|\bpyspark\b",
    "Hadoop": r"\bhadoop\b", "Kafka": r"\bkafka\b", "Airflow": r"\bairflow\b", "dbt": r"\bdbt\b",
    "Snowflake": r"\bsnowflake\b", "Databricks": r"\bdatabricks\b", "AWS": r"\baws\b|\bamazon web services\b",
    "GCP": r"\bgcp\b|\bgoogle cloud\b", "Azure": r"\bazure\b", "Docker": r"\bdocker\b", "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "Git": r"\bgit\b|\bgithub\b", "Linux": r"\blinux\b|\bunix\b", "React": r"\breact\b", "Node.js": r"\bnode(\.js)?\b",
    "REST APIs": r"\brest(ful)?\b|\bapis?\b", "Machine learning": r"\bmachine learning\b",
    "Deep learning": r"\bdeep learning\b|\bneural network", "Computer vision": r"\bcomputer vision\b|\bopencv\b|\bimage",
    "NLP": r"\bnlp\b|\bnatural language\b", "LLMs": r"\bllms?\b|\blarge language model|\bgenerative ai\b|\bgen ?ai\b",
    "Statistics": r"\bstatistic", "A/B testing": r"\ba/b test|\bexperimentation\b|\bhypothesis test",
    "Data visualization": r"\bdata visuali[sz]ation|\bdashboards?\b", "ETL": r"\betl\b|\bdata pipelines?\b",
    "Time series": r"\btime[- ]series\b|\bforecast", "Optimization": r"\boptimization\b",
    "Data structures & algorithms": r"\bdata structures\b|\balgorithms\b", "OOP": r"\bobject[- ]oriented\b",
}
SKILL_RE = {k: re.compile(v, re.I if k not in ("R",) else 0) for k, v in SKILLS.items()}


def skills_in(text: str) -> set[str]:
    return {k for k, r in SKILL_RE.items() if r.search(text or "")}


def score_jobs(resume: str, jobs: list[dict]) -> list[tuple[float, list[str], list[str]]]:
    """jobs: dicts with title + description. Returns (score 0-100, matched, missing) per job."""
    if not jobs:
        return []
    have = skills_in(resume)
    docs = [f'{j["title"]} {j["title"]} {j.get("description", "")}' for j in jobs]
    vec = TfidfVectorizer(stop_words="english", max_features=20000, ngram_range=(1, 2), sublinear_tf=True)
    m = vec.fit_transform([resume] + docs)
    sims = cosine_similarity(m[0], m[1:]).ravel()
    lo, hi = (sims.min(), sims.max()) if len(sims) > 1 else (0.0, max(sims.max(), 1e-9))
    out = []
    for j, s in zip(jobs, sims):
        want = skills_in(f'{j["title"]} {j.get("description", "")}')
        matched = sorted(want & have)
        missing = sorted(want - have)
        coverage = len(matched) / len(want) if want else 0.5
        text = (s - lo) / (hi - lo) if hi > lo else 0.5
        out.append((round(100 * (0.65 * coverage + 0.35 * text), 1), matched, missing))
    return out
