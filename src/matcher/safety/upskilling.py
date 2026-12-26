"""One practice idea per kind of skill, used for the offline upskilling tips."""

_SKILLS_BY_IDEA = {
    "write a small command-line program with it, with a README that shows how to run it": (
        "python java javascript typescript c cpp csharp go rust r scala kotlin swift php ruby bash"
    ),
    "build a small project on a public dataset, and write down what you measured": (
        "machine-learning deep-learning nlp computer-vision llm rag scikit-learn pytorch "
        "tensorflow keras xgboost hugging-face opencv mlflow"
    ),
    "answer three questions about a public dataset, and explain each result in plain words": (
        "statistics ab-testing pandas numpy matplotlib jupyter excel tableau power-bi"
    ),
    "build a small pipeline that loads, cleans and stores a public dataset": (
        "spark hadoop kafka airflow dbt etl snowflake bigquery databricks"
    ),
    "design a few related tables or collections, load sample data and write ten useful queries": (
        "sql postgresql mysql sql-server sqlite mongodb redis elasticsearch"
    ),
    "build a small service with two or three endpoints, input checks and tests": (
        "nodejs express nestjs django flask fastapi spring dotnet aspnet rails laravel "
        "rest-api graphql grpc microservices"
    ),
    "build a two-page interface that works on a phone, and publish it": (
        "react react-native nextjs vue angular svelte html css sass tailwind redux webpack"
    ),
    "use it to deploy or run one of your existing projects, and document each step": (
        "aws azure gcp docker kubernetes terraform ansible helm nginx linux prometheus grafana"
    ),
    "add it to one of your existing projects, so that every change is tracked or checked": (
        "git jenkins github-actions gitlab-ci ci-cd pytest"
    ),
}
_IDEA_BY_SKILL = {
    skill: idea for idea, skills in _SKILLS_BY_IDEA.items() for skill in skills.split()
}
_DEFAULT_IDEA = "follow one beginner guide, then build a small project that uses it"


def practice_idea(skill: str) -> str:
    return _IDEA_BY_SKILL.get(skill, _DEFAULT_IDEA)
