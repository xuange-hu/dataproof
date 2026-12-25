"""dataproof tests: license lineage, DAG cycles, proof chain, dual-format consistency."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dataproof import audit, passes, render_json, render_text  # noqa: E402


def setup(tmp_path: Path, datasets: list[dict]):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"datasets": datasets}), encoding="utf-8")
    return str(path)


def dataset(id="base", **kwargs):
    base = dict(id=id, license="CC-BY-SA-4.0", source="crawl", personal=False,
                consent=None, parent=None, hash="aaa111")
    base.update(kwargs)
    return base


def test_clean_lineage(tmp_path):
    report = audit(setup(tmp_path, [dataset()]))
    assert not report.findings
    assert report.order == ["base"] and report.proof


def test_license_conflict(tmp_path):
    parent = dataset(id="p", license="CC-BY-SA-4.0")
    child = dataset(id="c", license="MIT", parent="p")
    report = audit(setup(tmp_path, [parent, child]))
    assert "DP001" in {f.rule for f in report.findings}


def test_missing_consent(tmp_path):
    report = audit(setup(tmp_path, [dataset(personal=True, consent=None)]))
    assert "DP002" in {f.rule for f in report.findings}


def test_orphan_parent(tmp_path):
    report = audit(setup(tmp_path, [dataset(parent="missing")]))
    assert "DP003" in {f.rule for f in report.findings}


def test_cycle(tmp_path):
    a = dataset(id="a", parent="b")
    b = dataset(id="b", parent="a")
    report = audit(setup(tmp_path, [a, b]))
    assert "DP004" in {f.rule for f in report.findings}
    assert set(report.order) == {"a", "b"}


def test_missing_hash_and_unknown_license(tmp_path):
    report = audit(setup(tmp_path, [dataset(hash="", license="WTF")]))
    rules = {f.rule for f in report.findings}
    assert {"DP005", "DP006"} <= rules


def test_proof_binds_hash(tmp_path):
    first = audit(setup(tmp_path, [dataset(hash="aaa111")]))
    second = audit(setup(tmp_path, [dataset(hash="bbb222")]))
    assert first.proof != second.proof


def test_text_json_and_gate(tmp_path):
    report = audit(setup(tmp_path, [dataset(personal=True, parent="ghost")]))
    payload = json.loads(render_json(report))
    assert [f["rule"] for f in payload["findings"]] == [f.rule for f in report.sorted()]
    assert all(f.rule in render_text(report) for f in report.findings)
    assert not passes(report, "high")

def test_missing_input_exits_two(tmp_path):
    import importlib
    cli = importlib.import_module("dataproof.__main__")
    assert cli.main(['--manifest', str(tmp_path / "missing-input")]) == 2
