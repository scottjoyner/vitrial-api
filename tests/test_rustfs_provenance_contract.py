"""Hermetic contract for the recorded RustFS OCI digest provenance.

`docs/research/RUSTFS_CI_DIGEST_PIN_20261116.md` records which exact OCI index was
observed, and `.github/workflows/ci.yml` is supposed to pin that same index. If
either side drifts, the provenance claim becomes false while every existing test
still passes. These tests compare the two records without contacting a registry,
starting Docker, opening a socket or reading credentials. The validation prefix is
executed with synthetic `S3_IMAGE` values written to `tmp_path`; its Docker half is
never part of the executed script.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "research" / "RUSTFS_CI_DIGEST_PIN_20261116.md"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

SHA256_REF = re.compile(r"^sha256:[0-9a-f]{64}$")
HEX64 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
CI_PIN = re.compile(r"rustfs/rustfs@sha256:([0-9a-f]{64})")
LABELS = {
    "latest_index": re.compile(
        r"rustfs/rustfs:latest` OCI multi-platform index SHA256:\s*`([0-9a-f]{64})`"
    ),
    "amd64_child": re.compile(r"`linux/amd64` child manifest\s*`([0-9a-f]{64})`"),
    "arm64_child": re.compile(r"`linux/arm64` child manifest\s*`([0-9a-f]{64})`"),
    "versioned_index": re.compile(
        r"rustfs/rustfs:1\.0\.0` has a different\s*index digest\s*`([0-9a-f]{64})`"
    ),
}


def _setup_block() -> str:
    source = WORKFLOW.read_text(encoding="utf-8")
    marker = "      - name: Start S3-compatible object storage\n"
    assert source.count(marker) == 1
    start = source.index(marker)
    end = source.index("      - name: Create evidence bucket\n", start)
    entry = source[start:end]
    assert entry.count("        run: |\n") == 1
    return textwrap.dedent(entry.split("        run: |\n", 1)[1])


def validation_script() -> str:
    """The digest check only, cut before the first Docker command."""
    block = _setup_block()
    assert "if ! docker run" in block
    return block.split("if ! docker run", 1)[0]


def parse_record(text: str) -> dict:
    record = {}
    for label, pattern in LABELS.items():
        matches = pattern.findall(text)
        assert len(matches) == 1, f"expected one {label} digest, found {len(matches)}"
        record[label] = matches[0]
    record["ci_pins"] = CI_PIN.findall(text)
    return record


def record_is_consistent(record: dict) -> bool:
    pins = record["ci_pins"]
    return bool(
        pins
        and len(set(pins)) == 1
        and pins[0] == record["latest_index"]
        and all(SHA256_REF.fullmatch("sha256:" + value) for value in pins)
        and len({record[key] for key in LABELS}) == 4
    )


def run_validation(script: str, image: str | None) -> subprocess.CompletedProcess:
    env = {**os.environ}
    env.pop("S3_IMAGE", None)
    if image is not None:
        env["S3_IMAGE"] = image
    return subprocess.run(
        ["/bin/bash", "-ec", script],
        capture_output=True, text=True, env=env, timeout=5,
    )


@pytest.fixture()
def digest_cases(tmp_path: Path) -> tuple[Path, Path]:
    good = tmp_path / "valid-digests.txt"
    bad = tmp_path / "invalid-digests.txt"
    good.write_text("\n".join([
        "rustfs/rustfs@sha256:" + "a" * 64,
        "ghcr.io/vitrial/rustfs@sha256:" + "b" * 64,
        "localhost:5000/team/rustfs@sha256:" + "c" * 64,
    ]) + "\n", encoding="utf-8")
    bad.write_text("\n".join([
        "rustfs/rustfs:latest",                              # mutable tag
        "rustfs/rustfs@sha512:" + "a" * 128,                 # wrong algorithm
        "rustfs/rustfs@SHA256:" + "a" * 64,                  # algorithm case
        "rustfs/rustfs@sha256:" + "A" * 64,                  # hex case
        "rustfs/rustfs@sha256:" + "a" * 63,                  # short hex
        "rustfs/rustfs@sha256:" + "a" * 65,                  # long hex
        "rustfs/rustfs@sha256:" + "a" * 63 + "g",            # non-hex digit
        "rustfs/rustfs@sha256:" + "a" * 64 + "/latest",      # suffix payload
        "rustfs/rustfs@sha256:" + "a" * 64 + ";echo injected",
        " rustfs/rustfs@sha256:" + "a" * 64,                 # leading whitespace
        "sha256:" + "a" * 64,                                # no registry
    ]) + "\n", encoding="utf-8")
    return good, bad


def test_digest_validation_is_pure_and_checks_algorithm_and_hex_length():
    script = validation_script()
    assert "docker" not in script
    assert "curl" not in script
    assert "GITHUB_ENV" not in script


def test_synthetic_digest_strings_are_accepted_or_rejected_before_docker(digest_cases):
    script = validation_script()
    valid, invalid = digest_cases
    for line in valid.read_text(encoding="utf-8").splitlines():
        result = run_validation(script, line)
        assert result.returncode == 0, (line, result.stderr)
    for line in invalid.read_text(encoding="utf-8").splitlines():
        result = run_validation(script, line)
        assert result.returncode != 0, line
        assert "immutable OCI image" in result.stdout + result.stderr


def test_default_pin_is_accepted_without_an_override():
    result = run_validation(validation_script(), None)
    assert result.returncode == 0, result.stderr
    assert "object storage image (immutable digest)" in result.stdout


def test_synthetic_provenance_record_detects_pin_drift(tmp_path: Path):
    latest = "a" * 64
    bodies = {
        "consistent": f"""\
        - `docker.io/rustfs/rustfs:latest` OCI multi-platform index SHA256:
          `{latest}`
        - index includes `linux/amd64` child manifest
          `{'b' * 64}`;
          `linux/arm64` child manifest
          `{'c' * 64}`.
        - the separately tagged `rustfs/rustfs:1.0.0` has a different
          index digest `{'d' * 64}`.
        - CI defaults to `rustfs/rustfs@sha256:{latest}`.
        """,
        "drifted": f"""\
        - `docker.io/rustfs/rustfs:latest` OCI multi-platform index SHA256:
          `{latest}`
        - index includes `linux/amd64` child manifest
          `{'b' * 64}`;
          `linux/arm64` child manifest
          `{'c' * 64}`.
        - the separately tagged `rustfs/rustfs:1.0.0` has a different
          index digest `{'d' * 64}`.
        - CI defaults to `rustfs/rustfs@sha256:{'e' * 64}`.
        """,
    }
    records = {}
    for name, body in bodies.items():
        fixture = tmp_path / f"{name}.md"
        fixture.write_text(textwrap.dedent(body), encoding="utf-8")
        records[name] = parse_record(fixture.read_text(encoding="utf-8"))
    assert record_is_consistent(records["consistent"])
    assert not record_is_consistent(records["drifted"])


def test_documented_provenance_matches_the_workflow_pin():
    record = parse_record(DOC.read_text(encoding="utf-8"))
    assert record_is_consistent(record)
    assert CI_PIN.findall(WORKFLOW.read_text(encoding="utf-8")) == record["ci_pins"]
    assert all(
        HEX64.fullmatch(value)
        for value in record.values() if isinstance(value, str)
    )


def test_release_holds_remain_part_of_the_record():
    text = DOC.read_text(encoding="utf-8")
    assert "DRAFT RESEARCH; NO PRODUCTION DEPLOYMENT" in text
    assert "**not** proof of publisher" in text
    assert "must still PASS independently" in text
    assert "Production and native iOS139 acceptance remain **HOLD**" in text
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert 'test "' + chr(36) + '{S3_INTEGRATION:-0}" = "1" || {' in workflow
    assert "python scripts/validate_live_dependency_probe.py" in workflow
