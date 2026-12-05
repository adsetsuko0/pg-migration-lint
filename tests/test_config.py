from pg_migration_lint.config import load_config


def test_disable_list(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.pgmlint]\ndisable = ["mig001"]\n')
    assert load_config(tmp_path).disable == {"MIG001"}


def test_defaults_when_section_missing(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n")
    assert load_config(tmp_path).disable == set()