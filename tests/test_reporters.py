import json

from pg_migration_lint.engine import lint_sql
from pg_migration_lint.reporters import to_github, to_json, to_sarif


def _findings():
    return lint_sql("CREATE INDEX i ON t (a);", "m.sql")


def test_json():
    data = json.loads(to_json(_findings()))
    assert data["findings"][0]["rule"] == "MIG001"
    assert data["findings"][0]["line"] == 1


def test_sarif_structure():
    sarif = json.loads(to_sarif(_findings()))
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    assert run["results"][0]["ruleId"] == "MIG001"
    loc = run["results"][0]["locations"][0]["physicalLocation"]
    assert loc["region"]["startLine"] == 1
    assert loc["artifactLocation"]["uri"] == "m.sql"
    assert {"MIG001", "MIG010"} <= {r["id"] for r in run["tool"]["driver"]["rules"]}
    assert run["tool"]["driver"]["rules"][0]["helpUri"].endswith("docs/rules/MIG001.md")


def test_github_annotation():
    out = to_github(_findings())
    assert out.startswith("::error file=m.sql,line=1,title=MIG001")