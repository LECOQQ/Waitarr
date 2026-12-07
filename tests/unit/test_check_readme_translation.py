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


def test_the_repository_translation_is_current():
    root = SCRIPT.parents[1]
    english = (root / "README.md").read_text(encoding="utf-8")
    translated = (root / "README.fr.md").read_text(encoding="utf-8")
    assert check.problems(english, translated) == []
