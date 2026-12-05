import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .models import Finding
from .rules import ALL_RULES

REPO_URL = "https://github.com/adsetsuko0/pg-migration-lint"


def _version() -> str:
    try:
        return version("pg-migration-lint")
    except PackageNotFoundError:
        return "0.0.0"


def _uri(file: str) -> str:
    """Путь относительно текущей папки, со слэшами (так ждут GitHub и SARIF)."""
    try:
        return Path(file).resolve().relative_to(Path.cwd()).as_posix()
    except ValueError:
        return Path(file).as_posix()


def _message(f: Finding) -> str:
    return f"{f.rule.title}. {f.rule.why} Fix: {f.rule.fix}"


def to_json(findings: list[Finding]) -> str:
    data = {
        "version": _version(),
        "findings": [
            {
                "rule": f.rule.id,
                "severity": f.rule.severity,
                "title": f.rule.title,
                "file": _uri(f.file),
                "line": f.line,
                "sql": f.snippet,
                "why": f.rule.why,
                "fix": f.rule.fix,
            }
            for f in findings
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def to_sarif(findings: list[Finding]) -> str:
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "pgmlint",
                        "version": _version(),
                        "informationUri": REPO_URL,
                        "rules": [
                            {
                                "id": r.id,
                                "helpUri": f"{REPO_URL}/blob/main/docs/rules/{r.id}.md",
                                "shortDescription": {"text": r.title},
                                "fullDescription": {"text": r.why},
                                "help": {"text": r.fix},
                                "defaultConfiguration": {"level": r.severity},
                            }
                            for r in ALL_RULES
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": f.rule.id,
                        "level": f.rule.severity,
                        "message": {"text": _message(f)},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": _uri(f.file)},
                                    "region": {"startLine": max(f.line, 1)},
                                }
                            }
                        ],
                    }
                    for f in findings
                ],
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False)


def _esc_data(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _esc_prop(s: str) -> str:
    return _esc_data(s).replace(":", "%3A").replace(",", "%2C")


def to_github(findings: list[Finding]) -> str:
    """Аннотации GitHub Actions: ::error file=...,line=...,title=...::message"""
    lines = []
    for f in findings:
        title = _esc_prop(f"{f.rule.id} {f.rule.title}")
        lines.append(
            f"::{f.rule.severity} file={_esc_prop(_uri(f.file))},line={max(f.line, 1)},"
            f"title={title}::{_esc_data(_message(f))}"
        )
    return "\n".join(lines)