"""dataproof - training-data provenance and license lineage verifier.

Zero dependency. Builds a DAG from dataset manifests, detects license conflicts,
missing consent, orphan parents and cycles, and emits a SHA-256 provenance chain
over a topological order. Every finding carries the manifest line and raw line.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEV_ORDER = {s: i for i, s in enumerate(SEVERITIES)}

COMPAT: dict[str, set[str]] = {
    "MIT": {"MIT", "Apache-2.0", "BSD-3-Clause", "CC-BY-4.0"},
    "Apache-2.0": {"Apache-2.0", "MIT", "CC-BY-4.0"},
    "BSD-3-Clause": {"BSD-3-Clause", "MIT", "Apache-2.0"},
    "CC-BY-4.0": {"CC-BY-4.0", "MIT", "Apache-2.0"},
    "CC-BY-SA-4.0": {"CC-BY-SA-4.0"},
    "GPL-3.0": {"GPL-3.0", "MIT", "Apache-2.0"},
    "proprietary": {"proprietary"},
}


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str
    why: str


RULES: tuple[Rule, ...] = (
    Rule("DP001", "license conflict", "critical", "child license is not permitted by its parent license"),
    Rule("DP002", "missing consent", "high", "personal dataset has no recorded consent basis"),
    Rule("DP003", "orphan parent", "high", "parent dataset is not present in the manifest"),
    Rule("DP004", "provenance cycle", "critical", "dataset lineage contains a cycle"),
    Rule("DP005", "missing content hash", "medium", "dataset has no hash; lineage cannot be verified"),
    Rule("DP006", "unknown license", "medium", "license is not in the known compatibility table"),
)
RULE_BY_ID = {r.id: r for r in RULES}


@dataclass(frozen=True)
class Finding:
    source: str
    line: int
    rule: str
    title: str
    severity: str
    why: str
    evidence: str

    def as_dict(self) -> dict:
        return {
            "source": self.source, "line": self.line, "rule": self.rule,
            "title": self.title, "severity": self.severity, "why": self.why,
            "evidence": self.evidence,
        }


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    datasets: int = 0
    order: list[str] = field(default_factory=list)
    proof: str = ""

    def sorted(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: (SEV_ORDER[f.severity], f.source, f.line, f.rule))

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.severity] = out.get(f.severity, 0) + 1
        return out

    def as_dict(self) -> dict:
        return {
            "findings": [f.as_dict() for f in self.sorted()],
            "finding_count": len(self.findings),
            "counts": self.counts(),
            "datasets": self.datasets,
            "topological_order": self.order,
            "proof_sha256": self.proof,
            "notes": self.notes,
            "errors": self.errors,
        }


def _line_of(text: str, name: str) -> int:
    pattern = re.compile(r'"id"\s*:\s*"' + re.escape(name) + r'"')
    for idx, line in enumerate(text.splitlines(), 1):
        if pattern.search(line):
            return idx
    return 0


def _topological(nodes: dict[str, dict]) -> tuple[list[str], set[str]]:
    """Return (topological order, nodes participating in a cycle)."""
    indeg = {name: 0 for name in nodes}
    children: dict[str, list[str]] = {name: [] for name in nodes}
    for name, meta in nodes.items():
        parent = meta.get("parent")
        if parent in nodes:
            children[parent].append(name)
            indeg[name] += 1
    queue = sorted(n for n, d in indeg.items() if d == 0)
    order: list[str] = []
    while queue:
        current = queue.pop(0)
        order.append(current)
        for child in sorted(children[current]):
            indeg[child] -= 1
            if indeg[child] == 0:
                queue.append(child)
                queue.sort()
    cyclic = set(nodes) - set(order)
    return order, cyclic


def proof_chain(order: list[str], nodes: dict[str, dict]) -> str:
    digest = "0" * 64
    for name in order:
        payload = f"{digest}|{name}|{nodes[name].get('hash', '')}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return digest


def audit(manifest_path: str) -> Report:
    report = Report()
    try:
        with open(manifest_path, encoding="utf-8") as fh:
            raw = fh.read()
        cfg = json.loads(raw)
    except (OSError, ValueError) as exc:
        report.errors.append(f"{manifest_path}: {exc}")
        return report
    entries = cfg.get("datasets") if isinstance(cfg, dict) else None
    if not isinstance(entries, list):
        report.errors.append(f"{manifest_path}: expected a JSON object with a 'datasets' list")
        return report

    nodes: dict[str, dict] = {}
    lines: dict[str, int] = {}
    source = manifest_path.split("/")[-1].split("\\")[-1]

    def add(rule_id: str, line: int, evidence: str) -> None:
        rule = RULE_BY_ID[rule_id]
        report.findings.append(Finding(source, line, rule.id, rule.title,
                                       rule.severity, rule.why, evidence[:200]))

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("id") or "")
        if not name:
            continue
        nodes[name] = entry
        lines[name] = _line_of(raw, name)
    report.datasets = len(nodes)

    for name, meta in nodes.items():
        lineno = lines[name]
        evidence = raw.splitlines()[lineno - 1].strip() if lineno else f"id={name}"
        license_name = str(meta.get("license") or "")
        if license_name not in COMPAT:
            add("DP006", lineno, f"id={name} license={license_name}")
        if meta.get("personal") and not meta.get("consent"):
            add("DP002", lineno, f"id={name} personal=true consent missing")
        if not meta.get("hash"):
            add("DP005", lineno, f"id={name} hash missing")
        parent = meta.get("parent")
        if parent:
            if parent not in nodes:
                add("DP003", lineno, f"id={name} parent={parent} not in manifest")
            else:
                parent_license = str(nodes[parent].get("license") or "")
                allowed = COMPAT.get(parent_license, set())
                if license_name and license_name not in allowed:
                    add("DP001", lineno,
                        f"id={name} license={license_name} parent={parent} parent_license={parent_license}")

    order, cyclic = _topological(nodes)
    for name in sorted(cyclic):
        add("DP004", lines[name], f"id={name} participates in lineage cycle")
    report.order = order + sorted(cyclic)
    report.proof = proof_chain(report.order, nodes)

    if not report.findings:
        report.notes.append("lineage passed all provenance checks; absence of findings is not proof of rights")
    report.notes.append("license matrix is a conservative subset; legal review is still required")
    return report


def render_text(report: Report) -> str:
    lines = [
        "dataproof report",
        f"  datasets    : {report.datasets}",
        f"  findings    : {len(report.findings)}",
        f"  order       : {', '.join(report.order) or '(none)'}",
        f"  proof       : {report.proof}",
    ]
    for f in report.sorted():
        lines.append(f"  [{f.severity:<8}] {f.rule} {f.source}:{f.line} {f.title}")
        lines.append(f"             evidence: {f.evidence}")
    for n in report.notes:
        lines.append(f"  note: {n}")
    for e in report.errors:
        lines.append(f"  error: {e}")
    return "\n".join(lines)


def render_json(report: Report) -> str:
    return json.dumps(report.as_dict(), indent=2, ensure_ascii=False)


def passes(report: Report, fail_on: str | None) -> bool:
    if not fail_on or fail_on == "none":
        return True
    order = {s: i for i, s in enumerate(SEVERITIES)}
    limit = order.get(fail_on, len(SEVERITIES))
    return all(order[f.severity] > limit for f in report.findings)
