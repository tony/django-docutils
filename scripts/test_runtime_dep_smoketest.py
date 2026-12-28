"""Tests for the runtime dependency smoke test script.

The test that builds the project into a throwaway environment is far too slow
for the default loop, so it sits behind the ``scripts__runtime_dep_smoketest``
marker and only runs when explicitly requested, e.g.
``pytest -m scripts__runtime_dep_smoketest``. The rest run in-process.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import typing as t

import pytest

from scripts import runtime_dep_smoketest


class EntryPointFixture(t.NamedTuple):
    """A function an entry point calls, and the checks that must notice it."""

    test_id: str
    target: str
    expected: list[str]


ENTRY_POINT_FIXTURES: list[EntryPointFixture] = [
    EntryPointFixture(
        test_id="template_tag_and_filter",
        target="django_docutils.templatetags.django_docutils.publish_html_from_source",
        expected=["{% rst %} tag", "rst filter"],
    ),
    EntryPointFixture(
        test_id="template_backend",
        target="django_docutils.template.publish_parts_from_doctree",
        expected=["DocutilsTemplates", "DocutilsView"],
    ),
    EntryPointFixture(
        test_id="view",
        target="django_docutils.views.select_template",
        expected=["DocutilsView"],
    ),
]


@pytest.mark.parametrize(
    list(EntryPointFixture._fields),
    ENTRY_POINT_FIXTURES,
    ids=[fixture.test_id for fixture in ENTRY_POINT_FIXTURES],
)
def test_exercise_api_reaches_entry_point(
    monkeypatch: pytest.MonkeyPatch,
    test_id: str,
    target: str,
    expected: list[str],
) -> None:
    """A dependency missing inside an entry point fails that entry point's check.

    The publisher helpers keep working in each case, so a smoke test that
    renders through them alone would stay green.
    """

    def missing_dependency(*args: object, **kwargs: object) -> t.NoReturn:
        msg = "No module named 'undeclared'"
        raise ModuleNotFoundError(msg, name="undeclared")

    monkeypatch.setattr(target, missing_dependency)

    failures = runtime_dep_smoketest.exercise_api(verbose=False)

    assert [failure.partition(":")[0] for failure in failures] == expected
    assert all("undeclared" in failure for failure in failures)


@pytest.mark.scripts__runtime_dep_smoketest
def test_runtime_smoke_test_script() -> None:
    """Run ``scripts/runtime_dep_smoketest.py`` in a clean uvx environment.

    ``--isolated --no-cache --from .`` installs the project with only its
    ``[project].dependencies``, so anything imported at runtime but declared in
    a dependency group fails here.
    """
    uvx = shutil.which("uvx")
    if uvx is None:
        pytest.skip("uvx is required to run the runtime dependency smoke test")

    repo_root = pathlib.Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "runtime_dep_smoketest.py"

    result = subprocess.run(
        [
            uvx,
            "--isolated",
            "--no-cache",
            "--from",
            str(repo_root),
            "python",
            str(script_path),
        ],
        capture_output=True,
        text=True,
        cwd=str(repo_root),
        check=False,
    )

    if result.returncode != 0:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)

    assert result.returncode == 0, "runtime dependency smoke test failed"
