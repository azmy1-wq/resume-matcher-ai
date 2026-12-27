"""HTTP API around the hybrid matcher.

    uvicorn matcher.api.app:app

Interactive docs are served at /docs.
"""

import json
import logging
import secrets
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from matcher.api.body_limit import BodyLimitMiddleware
from matcher.api.schemas import MAX_BODY_BYTES, HealthResponse, MatchRequest, MatchResponse
from matcher.mode import current_mode
from matcher.ranking import HybridMatcher
from matcher.safety import review_flags
from matcher.taxonomy import extract_skills

CORPUS_PATH = Path(__file__).parents[3] / "data" / "synthetic" / "candidates.jsonl"

logger = logging.getLogger("uvicorn.error")  # uvicorn's own log, visible by default


def _read_corpus() -> Iterator[dict]:
    return map(json.loads, CORPUS_PATH.read_text(encoding="utf-8").splitlines())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Build the matcher once. Fitting it also loads the normalizer's taxonomy."""
    mode = current_mode()
    corpus = _read_corpus() if mode == "hybrid" else ()
    app.state.matcher = HybridMatcher(corpus=corpus, mode=mode)
    logger.info("matcher mode=%s model_version=%s", mode, app.state.matcher.config.model_version)
    yield


app = FastAPI(title="Resume Matcher API", version="1.2.0", lifespan=lifespan)
app.add_middleware(BodyLimitMiddleware, max_bytes=MAX_BODY_BYTES)


def get_matcher(request: Request) -> HybridMatcher:
    return request.app.state.matcher


Matcher = Annotated[HybridMatcher, Depends(get_matcher)]


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
    """Say what is wrong without FastAPI's default echo of the input.

    The input may be a whole resume, or a NaN that cannot be written as JSON.
    """
    detail = [{key: e[key] for key in ("type", "loc", "msg")} for e in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.get("/healthz")
def healthz(matcher: Matcher) -> HealthResponse:
    return HealthResponse(
        status="ok", mode=matcher.mode, model_version=matcher.config.model_version
    )


# A plain "def": FastAPI runs it in a thread, so scoring does not block other requests.
@app.post("/api/v1/match")
def match(body: MatchRequest, matcher: Matcher) -> MatchResponse:
    started = time.perf_counter()
    result = matcher.score(
        candidate={
            "raw_skills": [],
            "resume_text": body.candidate_resume,
            "years_exp": body.candidate_years_exp,
        },
        job={
            "title": body.job_title,
            "required_skills": body.required_skills,
            "preferred_skills": body.preferred_skills,
        },
    )
    response = MatchResponse(
        score=round(result.score, 1),
        matched_required=result.matched_required,
        missing_required=result.missing_required,
        review_flags=review_flags(body.candidate_resume),
        model_version=result.model_version,
        latency_ms=round((time.perf_counter() - started) * 1000, 2),
        request_id=f"req_{secrets.token_hex(3)}",
    )
    job_skills = body.required_skills + body.preferred_skills
    # The resume is personal data, so it is never logged.
    logger.info(
        "%s score=%s latency_ms=%s unknown_job_skills=%s/%s review_flags=%s",
        response.request_id,
        response.score,
        response.latency_ms,
        sum(not extract_skills(skill)["canonical_skills"] for skill in job_skills),
        len(job_skills),
        response.review_flags,
    )
    return response
