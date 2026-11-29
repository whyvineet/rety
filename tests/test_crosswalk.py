"""Tests for the error-code crosswalk (rety/crosswalk.py, rety/data/crosswalk.toml)."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from rety.adapters import ALL_ADAPTERS
from rety.crosswalk import _load, lookup_code_family
from rety.schema import RawInvocation

CAPTURED = Path(__file__).parent / "fixtures" / "captured"
REPO_ROOT = Path(__file__).parent.parent

# Same capture formats as tests/test_captured_end_to_end.py.
_EXTENSIONS = {"mypy": ".jsonl", "pyright": ".json", "pyrefly": ".json", "ty": ".txt"}


def _parse_captures() -> set[tuple[str, str]]:
    """Parse every captured output with its real adapter; return all (checker, code) pairs."""
    parsed: set[tuple[str, str]] = set()
    for checker, ext in _EXTENSIONS.items():
        for capture in sorted((CAPTURED / checker).glob(f"*{ext}")):
            raw = RawInvocation(
                checker,
                1,
                capture.read_text(encoding="utf-8"),
                "",
                0.0,
                "captured",
                cwd=str(REPO_ROOT),
            )
            with warnings.catch_warnings():
                warnings.simplefilter("error")  # an unrecognised line fails the test
                diagnostics = ALL_ADAPTERS[checker]().parse(raw)
            parsed |= {(d.checker, d.code) for d in diagnostics if d.code is not None}
    return parsed


@pytest.fixture(scope="module")
def parsed_captures() -> set[tuple[str, str]]:
    return _parse_captures()


def test_known_codes_map_to_a_shared_family() -> None:
    assert lookup_code_family("mypy", "arg-type") == "argument-type"
    assert lookup_code_family("pyright", "reportArgumentType") == "argument-type"
    assert lookup_code_family("pyrefly", "bad-argument-type") == "argument-type"
    assert lookup_code_family("ty", "invalid-argument-type") == "argument-type"


def test_unknown_or_missing_code_has_no_family() -> None:
    assert lookup_code_family("mypy", "misc") is None
    assert lookup_code_family("mypy", None) is None
    assert lookup_code_family("nope", "arg-type") is None


def test_every_capture_file_is_parsed() -> None:
    """A capture the adapters never read cannot back a mapping, so none may be ignored."""
    for checker, ext in _EXTENSIONS.items():
        stray = [p.name for p in (CAPTURED / checker).iterdir() if p.is_file() and p.suffix != ext]
        assert not stray, f"{checker} captures not covered by the {ext!r} glob: {stray}"


def test_every_adapter_parses_codes(parsed_captures: set[tuple[str, str]]) -> None:
    """An adapter silently returning no codes would otherwise make the check below vacuous."""
    for checker in _EXTENSIONS:
        assert any(c == checker for c, _ in parsed_captures), (
            f"{checker} adapter parsed no coded diagnostics from its captures"
        )


@pytest.mark.parametrize(("checker", "code"), sorted(_load()))
def test_every_mapping_is_backed_by_parsed_diagnostics(
    checker: str,
    code: str,
    parsed_captures: set[tuple[str, str]],
) -> None:
    """
    The table must only contain codes the checker's adapter really parses.

    Compares exact NormalizedDiagnostic.code values, not substrings of the raw
    capture: a code that only appears in a message, or that the adapter fails
    to extract, must not satisfy this test.
    """
    assert (checker, code) in parsed_captures, (
        f"{checker} code {code!r} is never produced by its adapter on the captured output"
    )
