"""Generate the seeded synthetic dataset: candidates, jobs and application outcomes.

Run ``python -m matcher.data_gen``. The same seed always writes byte-identical files:
all randomness comes from one ``random.Random(seed)``, dates are offsets from a fixed
start rather than the current time, and files are written as UTF-8 with LF newlines.

All people, resumes and outcomes here are invented.
"""

import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_SEED = 42
N_CANDIDATES = 300
N_JOBS = 60
N_OUTCOMES = 1200

# Six months: 1 January up to (not including) 1 July 2026.
WINDOW_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 7, 1, tzinfo=timezone.utc)
JOB_OPEN_DAYS = 45

# Canonical skill name -> other spellings people use for it.
SKILL_ALIASES: dict[str, list[str]] = {
    "Python": ["Python3", "Python 3"],
    "JavaScript": ["JS", "Java Script"],
    "TypeScript": ["TS", "Type Script"],
    "Node.js": ["NodeJS", "Node"],
    "React": ["React.js", "ReactJS"],
    "Java": ["Core Java"],
    "Go": ["Golang"],
    "SQL": ["Structured Query Language"],
    "PostgreSQL": ["Postgres", "psql"],
    "MongoDB": ["Mongo"],
    "Docker": ["Docker containers"],
    "Kubernetes": ["K8s", "kube"],
    "AWS": ["Amazon Web Services"],
    "Terraform": ["TF (Terraform)"],
    "Linux": ["GNU/Linux"],
    "Git": ["Git version control"],
    "CI/CD": ["CICD", "CI-CD"],
    "Machine Learning": ["ML", "Machine-Learning"],
    "Deep Learning": ["DL", "Deep-Learning"],
    "scikit-learn": ["sklearn", "scikit learn"],
    "PyTorch": ["Torch", "Py Torch"],
    "TensorFlow": ["Tensor Flow"],
    "NLP": ["Natural Language Processing"],
    "pandas": ["Pandas library"],
    "Spark": ["Apache Spark", "PySpark"],
    "Airflow": ["Apache Airflow"],
    "Excel": ["MS Excel", "Microsoft Excel"],
    "Tableau": ["Tableau Desktop"],
    "Power BI": ["PowerBI", "Power-BI"],
    "Statistics": ["Stats"],
}

# Role -> its core skills first, then related ones. Used for both jobs and candidates.
ROLES: dict[str, list[str]] = {
    "Backend Engineer": [
        "Python", "SQL", "PostgreSQL", "Docker", "Node.js", "Java", "Go", "Git", "AWS",
    ],
    "Frontend Engineer": ["JavaScript", "React", "TypeScript", "Git", "Node.js", "CI/CD"],
    "Full Stack Engineer": [
        "JavaScript", "Node.js", "React", "SQL", "MongoDB", "TypeScript", "Docker", "Git",
    ],
    "Data Analyst": ["SQL", "Excel", "Tableau", "Statistics", "Power BI", "Python", "pandas"],
    "Data Engineer": ["Python", "SQL", "Spark", "Airflow", "AWS", "PostgreSQL", "Docker"],
    "Machine Learning Engineer": [
        "Python", "Machine Learning", "scikit-learn", "PyTorch", "Deep Learning",
        "TensorFlow", "NLP", "Docker", "SQL",
    ],
    "DevOps Engineer": [
        "Linux", "Docker", "Kubernetes", "CI/CD", "Terraform", "AWS", "Git", "Python",
    ],
}

LEVEL_MIN_YEARS = {"Junior": 0, "Mid-level": 3, "Senior": 6}

CITIES = [
    "Bengaluru", "Berlin", "Cairo", "Jakarta", "Kuala Lumpur", "Lagos", "London",
    "Manila", "Nairobi", "New York", "São Paulo", "Singapore", "Toronto", "Warsaw",
]


def _timestamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _random_moment(rng: random.Random, start: datetime, end: datetime) -> datetime:
    """Pick a whole second in [start, end)."""
    return start + timedelta(seconds=rng.randrange(int((end - start).total_seconds())))


def _messy_skill(rng: random.Random, skill: str) -> str:
    """Write a canonical skill the way a person might type it."""
    text = rng.choice(SKILL_ALIASES[skill]) if rng.random() < 0.35 else skill
    case = rng.random()
    if case < 0.25:
        text = text.lower()
    elif case < 0.35:
        text = text.upper()
    if rng.random() < 0.15:
        text = rng.choice([f"{text} ", f" {text}", f" {text} "])
    return text


def _resume_text(
    rng: random.Random, role: str, city: str, years: int, raw_skills: list[str]
) -> str:
    skills = ", ".join(s.strip() for s in raw_skills)
    if years == 0:
        if not skills:
            return rng.choice(["", f"Recent graduate in {city}, looking for a first role."])
        return f"Recent graduate based in {city}. Coursework and projects using {skills}."
    unit = "year" if years == 1 else "years"
    opening = rng.choice([
        f"{role} with {years} {unit} of experience, based in {city}.",
        f"{years} {unit} working as a {role} in {city}.",
    ])
    work = rng.choice([
        "Built and maintained production systems with a small team.",
        "Worked with product and design to ship customer features.",
        "Improved reliability and cut manual work for internal teams.",
    ])
    return f"{opening} {work} Skills: {skills}."


def _make_candidates(rng: random.Random) -> tuple[list[dict], dict[str, set[str]]]:
    """Return candidate rows, plus each candidate's canonical skills for scoring."""
    rows = []
    true_skills = {}
    for number in range(1, N_CANDIDATES + 1):
        candidate_id = f"C{number:04d}"
        role = rng.choice(list(ROLES))
        city = rng.choice(CITIES)
        if rng.random() < 0.2:  # fresh graduate with a sparse profile
            years = 0
            count = rng.randint(0, 3)
        else:
            years = min(20, 1 + int(rng.expovariate(1 / 5)))
            count = rng.randint(4, 8)

        pool = ROLES[role]
        skills = rng.sample(pool, min(count, len(pool)))
        if years and rng.random() < 0.5:  # something picked up outside the main role
            skills.append(rng.choice([s for s in SKILL_ALIASES if s not in skills]))

        raw_skills = [_messy_skill(rng, s) for s in skills]
        if skills and rng.random() < 0.1:  # the same skill listed twice
            raw_skills.append(_messy_skill(rng, rng.choice(skills)))

        true_skills[candidate_id] = set(skills)
        rows.append({
            "candidate_id": candidate_id,
            "city": city,
            "years_exp": years,
            "raw_skills": raw_skills,
            "resume_text": _resume_text(rng, role, city, years, raw_skills),
        })
    return rows, true_skills


def _make_jobs(rng: random.Random) -> list[dict]:
    """Return job rows. Job skills stay canonical; only candidates write messily."""
    # Stop posting two weeks before the window closes so every job can get applicants.
    last_posting = WINDOW_END - timedelta(days=14)
    rows = []
    for number in range(1, N_JOBS + 1):
        role = rng.choice(list(ROLES))
        level = rng.choice(list(LEVEL_MIN_YEARS))
        core, related = ROLES[role][:4], ROLES[role][4:]
        rows.append({
            "job_id": f"J{number:03d}",
            "title": f"{level} {role}",
            "required_skills": rng.sample(core, rng.randint(2, 4)),
            "preferred_skills": rng.sample(related, rng.randint(1, min(3, len(related)))),
            "created_at": _timestamp(_random_moment(rng, WINDOW_START, last_posting)),
        })
    return rows


def _shortlist_probability(skills: set[str], years: int, job: dict) -> float:
    """Chance of a shortlist from skill overlap and experience only, never city."""
    required = job["required_skills"]
    preferred = job["preferred_skills"]
    required_share = sum(s in skills for s in required) / len(required)
    preferred_share = sum(s in skills for s in preferred) / len(preferred)
    min_years = LEVEL_MIN_YEARS[job["title"].split()[0]]
    experience = 1.0 if years >= min_years else years / min_years
    score = 4.0 * required_share + 1.0 * preferred_share + 1.5 * experience - 4.5
    return 1 / (1 + math.exp(-score))


def _make_outcomes(
    rng: random.Random,
    candidates: list[dict],
    true_skills: dict[str, set[str]],
    jobs: list[dict],
) -> list[dict]:
    """Return one row per application. Nobody applies to the same job twice."""
    fit = {}
    for candidate in candidates:
        skills = true_skills[candidate["candidate_id"]]
        # People mostly apply where they match, with some long shots.
        fit[candidate["candidate_id"]] = [
            0.1 + sum(s in skills for s in job["required_skills"]) / len(job["required_skills"])
            for job in jobs
        ]

    seen = set()
    rows = []
    while len(rows) < N_OUTCOMES:
        candidate = rng.choice(candidates)
        candidate_id = candidate["candidate_id"]
        job = rng.choices(jobs, weights=fit[candidate_id])[0]
        if (candidate_id, job["job_id"]) in seen:
            continue
        seen.add((candidate_id, job["job_id"]))

        opened = datetime.fromisoformat(job["created_at"])
        closes = min(opened + timedelta(days=JOB_OPEN_DAYS), WINDOW_END)
        chance = _shortlist_probability(true_skills[candidate_id], candidate["years_exp"], job)
        rows.append({
            "candidate_id": candidate_id,
            "job_id": job["job_id"],
            "applied_at": _timestamp(_random_moment(rng, opened, closes)),
            "shortlisted": int(rng.random() < chance),
        })
    rows.sort(key=lambda r: (r["applied_at"], r["candidate_id"], r["job_id"]))
    return rows


def generate(seed: int = DEFAULT_SEED) -> dict[str, list[dict]]:
    """Build the whole dataset in memory, keyed by table name."""
    rng = random.Random(seed)
    candidates, true_skills = _make_candidates(rng)
    jobs = _make_jobs(rng)
    outcomes = _make_outcomes(rng, candidates, true_skills, jobs)
    return {"candidates": candidates, "jobs": jobs, "outcomes": outcomes}


def write_dataset(out_dir: Path, seed: int = DEFAULT_SEED) -> list[Path]:
    """Write one JSONL file per table and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, rows in generate(seed).items():
        path = out_dir / f"{name}.jsonl"
        text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        path.write_bytes(text.encode("utf-8"))
        paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the synthetic dataset.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    for path in write_dataset(args.out, args.seed):
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
