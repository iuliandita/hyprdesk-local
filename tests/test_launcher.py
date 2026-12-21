import importlib.machinery
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

path = Path(__file__).resolve().parents[1] / "hyprdesk-local"
loader = importlib.machinery.SourceFileLoader("launcher", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
launcher = importlib.util.module_from_spec(spec)
loader.exec_module(launcher)


def test_output_required():
    with pytest.raises(SystemExit):
        launcher.parse_args(["share"])


def test_unknown_output(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "outputs", lambda: [{"name": "known"}])
    with pytest.raises(ValueError, match="known"):
        launcher.share(SimpleNamespace(output="missing", allow_input=False), tmp_path)


def test_session_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    directory = Path(launcher.tempfile.mkdtemp(prefix="hyprdesk.", dir=tmp_path))
    launcher.session_config(directory, "secret")
    assert directory.stat().st_mode & 0o777 == 0o700
    assert (directory / "config").stat().st_mode & 0o777 == 0o600
    assert (directory / "config").read_text() == ""
    assert (directory / "tokens").stat().st_mode & 0o777 == 0o600
    assert (directory / "tokens").read_text() == f"secret: unix_socket:{directory / 'vnc.sock'}\n"


@pytest.mark.parametrize("allow", [True, False])
def test_commands(tmp_path, allow):
    assert ("-d" in launcher.wayvnc_args(tmp_path, "test", allow)) is not allow
    args = launcher.websockify_args(tmp_path, 1234)
    assert args[1] == "127.0.0.1:1234"
    assert args[-2:] == ["--auth-source", "http://127.0.0.1:1234"]
    assert "ExpectOrigin" in args
    assert "ReadOnlyTokenFile" in args
    assert str(tmp_path / "tokens") in args
    assert "secret" not in args
    assert "--unix-target" not in args


def test_root(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert launcher.main(["outputs"]) == 1


def test_input_requires_tty(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "outputs", lambda: [{"name": "test"}])
    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: False)
    with pytest.raises(ValueError, match="terminal"):
        launcher.share(SimpleNamespace(output="test", allow_input=True), tmp_path)


def test_cleanup_on_start_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "outputs", lambda: [{"name": "test"}])
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(launcher.subprocess, "Popen", Mock(side_effect=OSError("failure")))
    with pytest.raises(OSError):
        launcher.share(SimpleNamespace(output="test", allow_input=False, port=1234), tmp_path)
    assert not list(tmp_path.glob("hyprdesk.*"))
