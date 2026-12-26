"""Time the match endpoint on this machine and print p50, p95 and p99.

    python scripts/benchmark_latency.py

It starts the API in its own process and calls it over local HTTP, one request at a time.
Each request is a different synthetic candidate and job, picked with a fixed seed.
"""

import argparse
import json
import math
import random
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2

DATA_DIR = Path(__file__).parents[1] / "data" / "synthetic"
WARMUP_REQUESTS = 20
JOBS_PER_PAGE = 20
LONG_RESUME_CHARS = 4_000  # the synthetic resumes are shorter than a real one


def percentile(values: list[float], percent: int) -> float:
    """Nearest rank: with 100 timings, p99 is the 99th fastest. Nothing is interpolated."""
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


def read(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA_DIR / name).read_text("utf-8").splitlines()]


def request_body(candidate: dict, job: dict, min_chars: int = 0) -> dict:
    text = candidate["resume_text"]
    if min_chars:
        text = (f"{text}\n" * (min_chars // len(text) + 1))[:min_chars]
    return {
        "candidate_resume": text,
        "candidate_years_exp": candidate["years_exp"],
        "job_title": job["title"],
        "required_skills": job["required_skills"],
        "preferred_skills": job["preferred_skills"],
    }


def timed_ms(client: httpx2.Client, bodies: list[dict]) -> float:
    """Milliseconds to send all the bodies, one after the other."""
    started = time.perf_counter()
    for body in bodies:
        client.post("/api/v1/match", json=body).raise_for_status()
    return (time.perf_counter() - started) * 1000


def wait_until_ready(client: httpx2.Client, server: subprocess.Popen) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("the API stopped while starting")
        try:
            client.get("/healthz").raise_for_status()
            return
        except httpx2.TransportError:
            time.sleep(0.1)
    raise RuntimeError("the API did not start within 30 seconds")


def benchmark(client: httpx2.Client, count: int) -> dict[str, list[float]]:
    rng = random.Random(42)
    # The API rejects a blank resume, and a few fresh graduates have one.
    candidates = [c for c in read("candidates.jsonl") if c["resume_text"].strip()]
    jobs = read("jobs.jsonl")
    pairs = [(rng.choice(candidates), rng.choice(jobs)) for _ in range(count)]
    pages = [(rng.choice(candidates), rng.sample(jobs, JOBS_PER_PAGE)) for _ in range(count)]

    timed_ms(client, [request_body(*pair) for pair in pairs[:WARMUP_REQUESTS]])
    return {
        "One match": [timed_ms(client, [request_body(*pair)]) for pair in pairs],
        f"One match, {LONG_RESUME_CHARS:,}-character resume": [
            timed_ms(client, [request_body(*pair, LONG_RESUME_CHARS)]) for pair in pairs
        ],
        f"Page of {JOBS_PER_PAGE} jobs, {JOBS_PER_PAGE} requests in a row": [
            timed_ms(client, [request_body(candidate, job) for job in page])
            for candidate, page in pages
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Time the match endpoint.")
    parser.add_argument("--count", type=int, default=100, help="timings per row (default: 100)")
    count = parser.parse_args().count
    if count < 1:
        parser.error("--count must be at least 1")

    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "matcher.api.app:app", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx2.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            wait_until_ready(client, server)
            results = benchmark(client, count)
    finally:
        server.terminate()
        server.wait()

    print(f"| Measured ({count} timings each) | p50 ms | p95 ms | p99 ms |")
    print("| --- | --- | --- | --- |")
    for name, timings in results.items():
        cells = " | ".join(f"{percentile(timings, p):.1f}" for p in (50, 95, 99))
        print(f"| {name} | {cells} |")


if __name__ == "__main__":
    main()
