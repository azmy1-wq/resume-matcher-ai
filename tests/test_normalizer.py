import json

import pytest

from matcher.data_gen import SKILL_ALIASES, generate
from matcher.taxonomy import extract_skills
from matcher.taxonomy.normalizer import EVERYDAY_WORDS, TAXONOMY_PATH, load_taxonomy

TAXONOMY = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))

# Week 1 display names whose canonical ID is not simply the lowercase name.
WEEK_1_IDS = {
    "Node.js": "nodejs",
    "CI/CD": "ci-cd",
    "Machine Learning": "machine-learning",
    "Deep Learning": "deep-learning",
    "Power BI": "power-bi",
}


def skills(text):
    return extract_skills(text)["canonical_skills"]


def week_1_id(name):
    return WEEK_1_IDS.get(name, name.lower())


# --- Taxonomy file ---


def test_taxonomy_meets_the_required_size():
    assert len(TAXONOMY) >= 60
    assert sum(len(aliases) for aliases in TAXONOMY.values()) >= 80


def test_every_alias_in_the_file_resolves_to_its_own_skill():
    for canonical, aliases in TAXONOMY.items():
        for alias in aliases:
            assert skills(alias) == [canonical], alias


def test_everyday_words_are_real_aliases():
    assert EVERYDAY_WORDS <= set(load_taxonomy())


def test_an_alias_claimed_by_two_skills_is_rejected(tmp_path):
    path = tmp_path / "taxonomy.json"
    path.write_text('{"terraform": ["tf"], "tensorflow": ["TF"]}', encoding="utf-8")
    with pytest.raises(ValueError, match="both 'terraform' and 'tensorflow'"):
        load_taxonomy(path)


# --- Matching ---


def test_resume_and_job_spellings_give_the_same_skills():
    resume = skills("NodeJS, Vue 3, C++, sklearn")
    job = skills("Node.js, Vue.js, C++, scikit-learn")
    assert resume == job == ["cpp", "nodejs", "scikit-learn", "vue"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C++", ["cpp"]),
        ("C#", ["csharp"]),
        (".NET", ["dotnet"]),
        ("Node.js", ["nodejs"]),
        ("C++/C#/.NET", ["cpp", "csharp", "dotnet"]),
        ("(C++), [C#]; Node.js!", ["cpp", "csharp", "nodejs"]),
        ("C#.NET", ["csharp"]),
        ("ASP.NET", ["aspnet"]),
        ("CI/CD", ["ci-cd"]),
        ("A/B testing", ["ab-testing"]),
    ],
)
def test_punctuation_skills(text, expected):
    assert skills(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I know Python.", ["python"]),
        ("I use C++. I also use C#.", ["cpp", "csharp"]),
        ("Built with Node.js.", ["nodejs"]),
        ("Languages: Python, Go.", ["go", "python"]),
        ("Python3.11 in production", ["python"]),
    ],
)
def test_skill_before_a_full_stop_or_version(text, expected):
    assert skills(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("React Native", ["react-native"]),
        ("SQL Server", ["sql-server"]),
        ("JavaScript", ["javascript"]),
        ("GitHub Actions", ["github-actions"]),
        ("React Native and React", ["react", "react-native"]),
    ],
)
def test_longer_skill_wins_over_the_shorter_one_inside_it(text, expected):
    assert skills(text) == expected


@pytest.mark.parametrize("text", ["Power BI", "power-bi", "POWER   BI", "Power\nBI", "ＰｏｗｅｒＢＩ"])
def test_case_spacing_and_unicode_variants(text):
    assert skills(text) == ["power-bi"]


def test_duplicates_collapse_to_one_skill_and_keep_each_spelling():
    assert extract_skills("sklearn, Node.js, NodeJS, scikit-learn, sklearn") == {
        "canonical_skills": ["nodejs", "scikit-learn"],
        "matched_aliases": ["Node.js", "NodeJS", "scikit-learn", "sklearn"],
    }


@pytest.mark.parametrize("text", [None, "", "   \n\t", "Friendly, punctual, great with people."])
def test_text_without_skills_gives_empty_lists(text):
    assert extract_skills(text) == {"canonical_skills": [], "matched_aliases": []}


def test_only_the_first_50_000_characters_are_read():
    filler = "a " * 25_000
    assert skills("Python " + filler + filler) == ["python"]
    assert skills(filler + "Python") == []


# --- False-positive traps ---


@pytest.mark.parametrize(
    "text",
    [
        "Google Sheets & good leadership",
        "Algorithms for cargo logistics",
        "Reactive, rapid and rigorous",
        "Digital gitter, excellent sparkling javanese",
        "Un goût pour le détail",
        "R&D budget owner",
        "R-squared of 0.9",
        "Go-to-market strategy",
        "Willing to go the extra mile",
        "Go live planning",
        "I excel at teamwork",
        "Able to react to change",
        "React quickly under pressure",
        "Replaced a failed node in the cluster",
        "Ideas that spark joy",
        "Jane R. Doe",
        "jane.python@example.com",
        "github.com/jane/python-scripts",
        "https://example.com/java",
        "main.go",
    ],
)
def test_lookalike_text_matches_nothing(text):
    assert skills(text) == []


def test_react_is_not_r():
    assert skills("React") == ["react"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("python, go, r, sql", ["go", "python", "r", "sql"]),
        ("services written in go", ["go"]),
        ("built with react for clients", ["react"]),
        ("Used Go to build APIs", ["go"]),
        ("- go\n- rust\n- react", ["go", "react", "rust"]),
        ("python/r", ["python", "r"]),
    ],
)
def test_everyday_words_still_match_when_used_as_skills(text, expected):
    assert skills(text) == expected


# --- Week 1 data ---


def test_every_week_1_spelling_is_covered():
    for name, aliases in SKILL_ALIASES.items():
        for spelling in [name, *aliases]:
            for text in (spelling, spelling.lower(), spelling.upper()):
                assert skills(text) == [week_1_id(name)], text


def test_all_week_1_candidates_normalize_exactly():
    ids = {
        spelling.lower(): week_1_id(name)
        for name, aliases in SKILL_ALIASES.items()
        for spelling in [name, *aliases]
    }
    for candidate in generate(seed=42)["candidates"]:
        expected = {ids[raw.strip().lower()] for raw in candidate["raw_skills"]}
        assert skills(", ".join(candidate["raw_skills"])) == sorted(expected)
        assert expected <= set(skills(candidate["resume_text"]))
