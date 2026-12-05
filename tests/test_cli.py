from typer.testing import CliRunner

from pg_migration_lint.cli import app

runner = CliRunner()


def test_exit_codes(tmp_path):
    bad = tmp_path / "bad.sql"
    bad.write_text("CREATE INDEX i ON t (a);")
    good = tmp_path / "good.sql"
    good.write_text("SELECT 1;")
    assert runner.invoke(app, ["lint", str(bad)]).exit_code == 1
    assert runner.invoke(app, ["lint", str(good)]).exit_code == 0


def test_warnings_do_not_fail_by_default(tmp_path):
    f = tmp_path / "w.sql"
    f.write_text("SET lock_timeout = '5s';\nALTER TABLE t DROP COLUMN a;")
    assert runner.invoke(app, ["lint", str(f)]).exit_code == 0
    assert runner.invoke(app, ["lint", str(f), "--fail-on", "warning"]).exit_code == 1


def test_directory_is_expanded(tmp_path):
    (tmp_path / "a.sql").write_text("CREATE INDEX i ON t (a);")
    res = runner.invoke(app, ["lint", str(tmp_path), "--format", "json"])
    assert res.exit_code == 1
    assert '"MIG001"' in res.stdout