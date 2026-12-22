import time

import pytest

from meftah.extract import extract_requirements, html_to_text, skills_in_text
from meftah.taxonomy import load_taxonomy

TAXONOMY = load_taxonomy()


def required(text, company="acme"):
    return set(extract_requirements(text, TAXONOMY, company).required)


def group(*names):
    return frozenset(names)


def test_html_to_text_keeps_bullets_and_decodes_entities():
    text = html_to_text("<h3>Requirements</h3><ul><li>R&amp;D</li><li>SQL</li></ul>")

    assert text.split("\n") == ["Requirements", "- R&D", "- SQL"]


def test_html_to_text_drops_script_content():
    assert "alert" not in html_to_text("<p>Hi</p><script>alert(1)</script>")


def test_and_list_creates_separate_requirements():
    assert required("Requirements\n- Python, SQL and Docker") == {
        group("Python"),
        group("SQL"),
        group("Docker"),
    }


def test_or_list_is_one_requirement_with_alternatives():
    assert required("Requirements\n- Experience in Python, Java, or Scala") == {
        group("Python", "Java", "Scala")
    }


def test_or_pair_followed_by_and_stays_separate():
    assert required("Requirements\n- Python or R, and SQL") == {
        group("Python", "R"),
        group("SQL"),
    }


def test_such_as_examples_are_alternatives():
    found = required("Requirements\n- Deep learning frameworks such as PyTorch, TensorFlow and JAX")

    assert found == {group("Deep Learning"), group("PyTorch", "TensorFlow", "JAX")}


def test_or_similar_suffix_makes_examples_alternatives():
    assert required("Requirements\n- Tableau, Looker or similar") == {group("Tableau", "Looker")}


def test_slash_means_alternatives():
    assert required("Requirements\n- AWS/GCP/Azure") == {group("AWS", "GCP", "Azure")}


def test_single_skill_absorbs_group_containing_it():
    text = "Requirements\n- Strong Python\n- Python or R for analysis"

    assert required(text) == {group("Python")}


def test_preferred_section_is_not_required():
    text = "Minimum qualifications\n- Python\nPreferred qualifications\n- Kubernetes"
    result = extract_requirements(text, TAXONOMY, "acme")

    assert set(result.required) == {group("Python")}
    assert result.preferred == {"Kubernetes"}


def test_inline_plus_is_preferred():
    result = extract_requirements("Requirements\n- Python\n- Docker is a plus", TAXONOMY, "acme")

    assert set(result.required) == {group("Python")}
    assert result.preferred == {"Docker"}


def test_responsibilities_and_benefits_are_ignored():
    text = "What you'll do\n- Build Spark jobs\nWhat you bring\n- SQL\nBenefits\n- Excel training"

    assert required(text) == {group("SQL")}


def test_whole_text_is_used_when_no_requirements_heading_exists():
    assert required("Join us. We need someone who knows Python and SQL.") == {
        group("Python"),
        group("SQL"),
    }


def test_sentence_with_skill_is_not_mistaken_for_heading():
    assert required("Requirements\nYou have experience with Python") == {group("Python")}


def test_employers_own_product_is_ignored():
    text = "Requirements\n- Python\n- Passion for Databricks"

    assert required(text, company="databricks") == {group("Python")}


def test_ambiguous_words_are_not_skills():
    text = "Requirements\n- You excel at R&D, go the extra mile, and spark joy in Series C startups"

    assert required(text) == set()


def test_ambiguous_names_are_found_in_skill_context():
    found = skills_in_text("Languages: R, Go, C/C++ and Excel", TAXONOMY)

    assert found == {"R", "Go", "C", "C++", "Excel"}


def test_aliases_resolve_to_canonical_name():
    found = skills_in_text("sklearn, large language models, k8s, PySpark", TAXONOMY)

    assert found == {"scikit-learn", "LLMs & GenAI", "Kubernetes", "Spark"}


def test_java_is_not_found_inside_javascript():
    assert skills_in_text("JavaScript", TAXONOMY) == {"JavaScript"}


def test_known_skills_imply_broader_ones():
    known = TAXONOMY.expand({"PyTorch"})

    assert {"PyTorch", "Deep Learning", "Machine Learning"} <= known


def test_empty_text_has_no_requirements():
    result = extract_requirements("", TAXONOMY, "acme")

    assert result.required == ()
    assert result.preferred == frozenset()


def test_field_of_study_is_not_a_skill():
    text = (
        "Requirements\n- PhD in Computer Science, Machine Learning, or a related field, with Python"
        "\n- Bachelor's degree in Statistics or Mathematics"
    )

    assert required(text) == {group("Python")}


def test_skills_after_a_degree_are_still_found():
    text = "Requirements\n- Bachelor's degree in Computer Science and experience with SQL"

    assert required(text) == {group("SQL")}


def test_category_before_parenthesis_is_not_an_alternative():
    text = "Requirements\n- Cloud data warehouses (Snowflake, BigQuery, or similar)"

    assert required(text) == {group("Data Warehousing"), group("Snowflake", "BigQuery")}


def test_or_followed_by_unknown_skill_still_means_alternatives():
    assert required("Requirements\n- TypeScript, Python, or Brainfuck") == {
        group("TypeScript", "Python")
    }


def test_parenthesised_list_means_alternatives():
    text = "Requirements\n- At least one systems language (Java, C++, Python)"

    assert required(text) == {group("Java", "C++", "Python")}


def test_one_of_the_following_with_colon():
    text = "Requirements\n- Proficiency in one of the following languages: Go, Java, C++"

    assert required(text) == {group("Go", "Java", "C++")}


def test_one_of_covers_the_whole_list_despite_vendor_words():
    text = "Requirements\n- At least one of the following: SQL, Microsoft Power BI, Tableau, or another tool"

    assert required(text) == {group("SQL", "Power BI", "Tableau")}


def test_options_end_where_the_next_requirement_starts():
    text = "Requirements\n- Analytical tools like R/Python and familiarity with SQL"

    assert required(text) == {group("R", "Python"), group("SQL")}


def test_or_list_with_unknown_items_in_between():
    text = "Requirements\n- Experience in distributed systems, virtualization, cloud platforms, or ML systems"

    assert required(text) == {group("Distributed Systems", "Machine Learning")}


def test_parenthesis_after_a_general_word_lists_everything_needed():
    text = "Requirements\n- Solid technical foundation (SQL, Python, statistical analysis)"

    assert required(text) == {group("SQL"), group("Python"), group("Statistics")}


def test_including_with_and_requires_everything():
    text = "Requirements\n- Data skills including SQL and Python"

    assert required(text) == {group("SQL"), group("Python")}


def test_company_blurb_is_ignored_when_there_is_no_requirements_heading():
    text = "Acme runs on AWS and Kubernetes worldwide.\nYou have experience with SQL."

    assert required(text) == {group("SQL")}


def test_go_before_or_is_the_language():
    assert required("Requirements\n- Strong Go or Python skills") == {group("Go", "Python")}


def test_snowflake_schema_is_not_the_product():
    assert required("Requirements\n- Star/snowflake schemas and SQL") == {group("SQL")}
    assert required("Requirements\n- Snowflake and SQL") == {group("Snowflake"), group("SQL")}


def test_machine_learning_algorithms_is_only_machine_learning():
    text = "Requirements\n- Experience creating machine learning algorithms"

    assert required(text) == {group("Machine Learning")}


def test_cloud_infrastructure_examples_are_alternatives():
    text = "Requirements\n- Expertise in cloud infrastructure (AWS, GCP, Azure)"

    assert required(text) == {group("AWS", "GCP", "Azure")}


def test_sentence_transformers_library_does_not_imply_deep_learning():
    found = skills_in_text("Gensim, Sentence Transformers", TAXONOMY)

    assert found == {"NLP"}
    assert "Deep Learning" not in TAXONOMY.expand(found)


@pytest.mark.parametrize(
    "line,expected",
    [
        ("Bachelor's degree in Computer Science, proficiency in Python and SQL", {"Python", "SQL"}),
        ("BS in CS and strong Python, SQL, Docker skills", {"Python", "SQL", "Docker"}),
        ("Master's degree and 3 years of Python, SQL experience", {"Python", "SQL"}),
        ("Currently a student with knowledge of Python and SQL", {"Python", "SQL"}),
        ("Enrolled in a BSc program, comfortable in Python and SQL", {"Python", "SQL"}),
        ("BS in Computer Science or equivalent experience in distributed systems", {"Distributed Systems"}),
    ],
)
def test_degree_line_keeps_the_skills_beside_it(line, expected):
    assert required("Requirements\n- " + line) == {group(s) for s in expected}


@pytest.mark.parametrize(
    "line,needed,optional",
    [
        ("Python and SQL required, Docker is a plus", {"Python", "SQL"}, {"Docker"}),
        ("Strong SQL and Python skills; Tableau preferred", {"Python", "SQL"}, {"Tableau"}),
        ("Experience with Python and SQL. Spark is a bonus.", {"Python", "SQL"}, {"Spark"}),
        ("Spark, Kafka, or Airflow is a plus", set(), {"Spark", "Kafka", "Airflow"}),
        ("Preferred: Docker; Kubernetes", set(), {"Docker", "Kubernetes"}),
        ("BI tools (e.g. Tableau) are a plus", set(), {"Tableau"}),
    ],
)
def test_optional_clause_does_not_make_the_whole_line_optional(line, needed, optional):
    result = extract_requirements("Requirements\n- SciPy\n- " + line, TAXONOMY, "acme")

    assert set(result.required) == {group(s) for s in needed | {"SciPy"}}
    assert result.preferred == optional


@pytest.mark.parametrize("text", ["GİT", "SCİKİT-LEARN", "ſql"])
def test_unusual_unicode_letters_do_not_crash(text):
    skills_in_text(text, TAXONOMY)


@pytest.mark.parametrize("text", ["Python and C", "C and C++", "Java, Python, and C."])
def test_c_is_found_in_ordinary_lists(text):
    assert "C" in skills_in_text(text, TAXONOMY)


def test_go_no_go_is_not_a_language():
    assert skills_in_text("Own Go/No-Go decisions", TAXONOMY) == set()


def test_short_sentence_with_a_heading_word_does_not_end_the_section():
    text = "Requirements\nStrong Python\nPassion for our mission and impact\nSolid SQL"

    assert required(text) == {group("Python"), group("SQL")}


@pytest.mark.parametrize(
    "text",
    [
        "," * 80_000,
        "Python" + ", " * 40_000 + "x SQL",
        "a" + "\u2003" * 80_000 + "b",
        "like ; " * 12_000,
        "<li " * 20_000,
        "<script " * 10_000,
        "<script>" * 10_000,
        "degree " * 11_000,
        "experience 1" + "\u2003" * 80_000,
        "\n".join(["Python" + "," * 1_900 + "or"] * 40),
    ],
    ids=["commas", "gap", "wide-spaces", "markers", "open-li", "open-script-tag", "unclosed-scripts", "degrees", "years", "or-lists"],
)
def test_hostile_text_is_processed_quickly(text):
    started = time.perf_counter()

    extract_requirements("Requirements\n- " + text, TAXONOMY, "acme")

    assert time.perf_counter() - started < 2
