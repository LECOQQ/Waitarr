import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_readme_translation.py"
spec = importlib.util.spec_from_file_location(
    "check_readme_translation", SCRIPT
)
assert spec and spec.loader
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

ENGLISH = "# Title\n\nimage: x:0.4.0 # x-release-please-version\n"


def french(
    marker: str, body: str = "image: x:0.4.0 # x-release-please-version\n"
):
    return f"<!-- translates: README.md {marker} -->\n{body}"


def test_a_marker_matching_the_english_file_passes():
    assert check.problems(ENGLISH, french(check.fingerprint(ENGLISH))) == []


def test_a_missing_marker_fails_and_names_the_command():
    errors = check.problems(ENGLISH, "# Titre\n")
    assert any(check.UPDATE in e for e in errors)


def test_an_outdated_marker_fails_and_names_the_command():
    errors = check.problems(
        ENGLISH + "new line\n", french(check.fingerprint(ENGLISH))
    )
    assert any(check.UPDATE in e for e in errors)


def test_a_release_bump_alone_keeps_the_marker_valid():
    bumped = ENGLISH.replace("0.4.0", "0.5.0")
    body = "image: x:0.5.0 # x-release-please-version\n"
    assert (
        check.problems(bumped, french(check.fingerprint(ENGLISH), body)) == []
    )


def test_a_stale_version_in_the_translation_fails():
    body = "image: x:0.3.0 # x-release-please-version\n"
    errors = check.problems(ENGLISH, french(check.fingerprint(ENGLISH), body))
    assert any("x-release-please-version" in e for e in errors)


def test_a_page_whose_original_moved_on_fails_until_updated(tmp_path):
    original = tmp_path / "REFERENCE.md"
    original.write_text("# Reference\n", encoding="utf-8")
    page = f"---\ntranslates: REFERENCE.md {'0' * 12}\n---\n"

    errors = check.page_problems("docs/fr/reference.md", page, tmp_path)
    assert any(check.UPDATE in e for e in errors)

    updated = check.update_page(page, tmp_path)
    assert check.page_problems("docs/fr/reference.md", updated, tmp_path) == []


def test_the_french_reference_names_its_original_and_is_current():
    docs = SCRIPT.parents[1] / "docs"
    for page, original in {
        "fr/configuration.md": "CONFIGURATION.md",
        "fr/compatibilite.md": "COMPATIBILITY.md",
    }.items():
        text = (docs / page).read_text(encoding="utf-8")
        found = check.PAGE_MARKER.search(text)
        assert found and found[1] == original
        assert check.page_problems(page, text) == []


def test_the_repository_translation_is_current():
    root = SCRIPT.parents[1]
    english = (root / "README.md").read_text(encoding="utf-8")
    translated = (root / "README.fr.md").read_text(encoding="utf-8")
    assert check.problems(english, translated) == []
