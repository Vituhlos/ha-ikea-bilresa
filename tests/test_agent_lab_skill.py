"""The bilresa-agent-lab skill stays loadable, portable and true to the CLIs.

* the frontmatter is valid and names the skill's directory;
* every relative link and every repository path it names exists;
* every command it shows parses with the real argument parser (nothing runs);
* every Python snippet compiles;
* no absolute machine path, location of the external lab, work-package name or
  line number is written down.
"""

from __future__ import annotations

from pathlib import Path
import re
import shlex
import sys

import pytest
import yaml

from tests.lab.agentlab import __main__ as lab_cli

ROOT = Path(__file__).parents[1]
SKILL = ROOT / ".claude" / "skills" / "bilresa-agent-lab"
sys.path.insert(0, str(ROOT / "tools"))

import lab_coverage  # noqa: E402
import lab_diff  # noqa: E402
import lab_mutate  # noqa: E402

FILES = [
    SKILL / "SKILL.md",
    *sorted((SKILL / "references").glob("*.md")),
    ROOT / "docs" / "AGENT_LAB.md",
    ROOT / "tests" / "lab" / "agentlab" / "README.md",  # the command reference
    ROOT / "docs" / "AGENT_LAB_COVERAGE_MUTATION.md",
]
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\]\(([^)\s]+)\)")
REPO_PATH = re.compile(
    r"`((?:tests|tools|docs|custom_components|\.claude)/[\w./-]*[\w/])`"
)


def _blocks(language: str | None = None) -> list[tuple[Path, str]]:
    return [
        (path, match.group(2))
        for path in FILES
        for match in FENCE.finditer(path.read_text(encoding="utf-8"))
        if language is None or match.group(1) == language
    ]


def _commands(prefix: str) -> list[str]:
    return [
        line.strip()
        for _, block in _blocks()
        for line in block.splitlines()
        if line.strip().startswith(prefix)
    ]


def test_the_frontmatter_names_the_skill_and_says_when_to_use_it() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    meta = yaml.safe_load(text.split("---\n")[1])
    assert set(meta) == {"name", "description"}
    assert meta["name"] == SKILL.name
    assert re.fullmatch(r"[a-z0-9-]{1,64}", meta["name"])
    assert 200 <= len(meta["description"]) <= 1024
    assert "Use when" in meta["description"]
    # the entry point stays short: details belong in references/
    assert len(text.splitlines()) <= 120


def test_every_reference_is_linked_from_the_skill() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for path in (SKILL / "references").glob("*.md"):
        assert f"](references/{path.name})" in text, path.name


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_link_and_repository_path_exists(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    missing = [
        target
        for target in LINK.findall(text)
        if not target.startswith(("http://", "https://", "#"))
        and not (path.parent / target.split("#")[0]).exists()
    ]
    missing += [p for p in REPO_PATH.findall(text) if not (ROOT / p).exists()]
    assert missing == []


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_absolute_machine_path_or_external_location(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"\b[A-Za-z]:[\\/]", text)
    assert not re.search(r"(?<![\w$.])/(?:Users|home|mnt|tmp)/", text)
    assert "BILRESA-RESEARCH" not in text
    assert "heldout-lab" not in text
    # permanent docs: no work-package names, branch names or line numbers that rot
    assert not re.search(r"\bAL-0\d|\bWP-[A-Z]\b|lab/al0\d", text)
    assert not re.search(r"\.py:\d+", text)


def test_every_lab_command_parses(monkeypatch, tmp_path) -> None:
    commands = _commands("python -m tests.lab.agentlab")
    assert len(commands) >= 10
    # parsing only: every action is replaced, and a run reads no real file
    monkeypatch.setattr(lab_cli, "_tools", lambda args: 0)
    monkeypatch.setattr(lab_cli, "_experiment", lambda args: 0)
    monkeypatch.setattr(lab_cli, "describe", dict)
    monkeypatch.setattr(lab_cli, "_emit", lambda text, out: None)
    monkeypatch.chdir(tmp_path)
    for command in commands:
        argv = shlex.split(command)[3:]
        try:
            lab_cli.main(argv)
        except SystemExit as err:  # argparse rejected it
            pytest.fail(f"{command!r} does not parse: exit {err.code}")


def test_every_lab_diff_command_parses() -> None:
    commands = _commands("python tools/lab_diff.py")
    assert len(commands) >= 3
    for command in commands:
        args = lab_diff.parser().parse_args(shlex.split(command)[2:])
        assert args.a and args.b, command
        assert args.corpus or args.seeds or args.recordings, command


@pytest.mark.parametrize(
    ("prefix", "tool"),
    [
        ("python tools/lab_coverage.py", lab_coverage),
        ("python tools/lab_mutate.py", lab_mutate),
    ],
)
def test_every_coverage_and_mutation_command_parses(prefix: str, tool) -> None:
    commands = _commands(prefix)
    assert commands
    for command in commands:
        try:
            tool.parser().parse_args(shlex.split(command)[2:])
        except SystemExit as err:  # argparse rejected it
            pytest.fail(f"{command!r} does not parse: exit {err.code}")


def test_every_python_snippet_compiles() -> None:
    snippets = _blocks("python")
    assert snippets
    for path, code in snippets:
        compile(code, str(path), "exec")  # compiles, as a module would; runs nothing
