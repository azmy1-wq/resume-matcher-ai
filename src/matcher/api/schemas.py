"""Request and response bodies of the API, with their validation bounds."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from matcher.mode import Mode

MAX_RESUME_BYTES = 50_000
# Room for the largest valid request, even with every character escaped as \uXXXX in the JSON.
MAX_BODY_BYTES = 512_000
MAX_SKILLS = 100  # required and preferred together
MAX_SKILL_CHARS = 100
MAX_TITLE_CHARS = 200
MAX_YEARS_EXP = 60


def _check_resume(text: str) -> str:
    if not text.strip():
        raise ValueError("must not be blank")
    if not any(char.isalnum() for char in text):  # emoji, punctuation or invisible characters
        raise ValueError("must contain letters or digits")
    size = len(text.encode("utf-8"))
    if size > MAX_RESUME_BYTES:
        raise ValueError(f"must be at most {MAX_RESUME_BYTES} bytes in UTF-8, got {size}")
    return text


Skill = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SKILL_CHARS)
]


class MatchRequest(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "candidate_resume": "BSCS grad skilled in Python, SQL, FastAPI, Git...",
                "candidate_years_exp": 1.5,
                "job_title": "Junior AI Engineer",
                "required_skills": ["python", "fastapi", "sql", "docker"],
                "preferred_skills": ["pytest", "redis"],
            }
        },
    )

    candidate_resume: Annotated[str, AfterValidator(_check_resume)] = Field(
        min_length=1, description=f"Resume text, at most {MAX_RESUME_BYTES} bytes in UTF-8"
    )
    candidate_years_exp: float = Field(ge=0, le=MAX_YEARS_EXP, allow_inf_nan=False)
    job_title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_CHARS)
    ] = Field(description="The first word sets the level: junior, mid-level or senior")
    required_skills: list[Skill] = Field(min_length=1, max_length=MAX_SKILLS)
    preferred_skills: list[Skill] = Field(
        default_factory=list,
        max_length=MAX_SKILLS,
        description=f"At most {MAX_SKILLS} skills counting the required ones",
    )

    @model_validator(mode="after")
    def _check_total_skills(self) -> Self:
        total = len(self.required_skills) + len(self.preferred_skills)
        if total > MAX_SKILLS:
            raise ValueError(f"at most {MAX_SKILLS} skills in total are allowed, got {total}")
        return self


class MatchResponse(BaseModel):
    score: float = Field(ge=0, le=100, description="Fit from 0 to 100, not a hiring probability")
    matched_required: list[str]
    missing_required: list[str]
    review_flags: list[str] = Field(
        description="Reasons for a human to read the resume. They never change the score"
    )
    model_version: str
    latency_ms: float = Field(ge=0, description="Time spent scoring, without network time")
    request_id: str = Field(description="Also written to the server log")


class HealthResponse(BaseModel):
    status: Literal["ok"]
    mode: Mode
    model_version: str
