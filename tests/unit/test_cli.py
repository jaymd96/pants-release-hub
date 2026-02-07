"""Tests for CLI entry point."""

from pants_release_hub.__main__ import main


class TestCLI:
    def test_detect_version_text(self, capsys):
        code = main(["detect-version", "1.0.0"])
        assert code == 0
        out = capsys.readouterr().out
        assert "1.0.0" in out
        assert "sls" in out
        assert "release" in out

    def test_detect_version_json(self, capsys):
        code = main(["detect-version", "1.0.0-rc1", "--json"])
        assert code == 0
        out = capsys.readouterr().out
        assert '"format": "sls"' in out
        assert '"release_type": "release_candidate"' in out

    def test_detect_version_unknown(self, capsys):
        code = main(["detect-version", "latest"])
        assert code == 0
        out = capsys.readouterr().out
        assert "unknown" in out
