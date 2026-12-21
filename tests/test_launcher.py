import importlib.machinery
import importlib.util
import json
import os
import socket
import struct
import zlib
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
        launcher.share(launcher.parse_args(["share", "--output", "missing"]), tmp_path)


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
    wayvnc = launcher.wayvnc_args(tmp_path, "test", allow)
    assert ("-d" in wayvnc) is not allow
    assert "--disable-resizing" in wayvnc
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
        launcher.share(
            launcher.parse_args(["share", "--output", "test", "--allow-input"]), tmp_path
        )


def test_cleanup_on_start_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "outputs", lambda: [{"name": "test"}])
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(launcher.subprocess, "Popen", Mock(side_effect=OSError("failure")))
    with pytest.raises(OSError):
        launcher.share(launcher.parse_args(["share", "--output", "test"]), tmp_path)
    assert not list(tmp_path.glob("hyprdesk.*"))


def test_output_removed_event():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        stream = (
            b'{"code":0,"id":"hyprdesk"}{"method":"output-removed","params":{"name":"other"}}\n'
            b'{"method":"output-removed","params":{"name":"te'
        )
        theirs.sendall(stream)
        messages = launcher.read_messages(ours)
        assert next(messages)["code"] == 0
        lost = Mock()
        theirs.sendall(b'st"}}')
        theirs.close()
        launcher.watch_output(messages, "test", lost)
        lost.assert_called_once()


def test_busy_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        with pytest.raises(ValueError, match="in use"):
            launcher.free_port(sock.getsockname()[1])


@pytest.mark.parametrize(
    "argv",
    [
        ["share"],
        ["share", "--output", "a", "--headless"],
        ["share", "--headless", "big"],
        ["share", "--output", "a", "--confirm", "a"],
    ],
)
def test_bad_share_args(argv):
    with pytest.raises(SystemExit):
        launcher.parse_args(argv)


def test_confirm_must_match(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "outputs", lambda: [{"name": "test"}])
    args = launcher.parse_args(["share", "--output", "test", "--allow-input", "--confirm", "x"])
    with pytest.raises(ValueError, match="'test'"):
        launcher.share(args, tmp_path)


def test_capture_and_png():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        pixels = bytes([1, 2, 3, 0, 4, 5, 6, 0])
        theirs.sendall(b"\x00\x00" + struct.pack(">HHHHHi", 1, 0, 0, 2, 1, 0) + pixels)
        width, height, frame = launcher.capture(ours, 2, 1)
    assert (width, height, bytes(frame)) == (2, 1, pixels)
    data = launcher.png(width, height, frame)
    assert data.startswith(b"\x89PNG")
    idat = data[data.index(b"IDAT") + 4 : data.index(b"IEND") - 8]
    assert zlib.decompress(idat) == bytes([0, 3, 2, 1, 6, 5, 4])


def test_keysyms():
    assert [launcher.keysym(k) for k in ("a", "\n", "ctrl", "F5", "\u20ac")] == [
        0x61,
        0xFF0D,
        0xFFE3,
        0xFFC2,
        0x010020AC,
    ]


def test_capture_ignores_repeated_size():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        size = struct.pack(">HHHHi", 0, 0, 2, 1, -223)
        pixels = struct.pack(">HHHHi", 0, 0, 2, 1, 0) + bytes(8)
        theirs.sendall(b"\x00\x00" + struct.pack(">H", 2) + size + pixels)
        assert launcher.capture(ours, 2, 1)[:2] == (2, 1)


def test_text_checks():
    assert launcher.text_keysyms("a\n") == [[0x61], [0xFF0D]]
    with pytest.raises(ValueError, match="ASCII"):
        launcher.text_keysyms("caf\u00e9")
    assert launcher.lua('say "hi" \\ there') == '"say \\"hi\\" \\\\ there"'
    with pytest.raises(ValueError):
        launcher.lua("a\nb")


@pytest.mark.parametrize(
    ("returncode", "stdout", "lua_works"),
    [
        (0, "unknown request", True),
        (7, "error: dispatch in lua is a shorthand for hl.dispatch(...)", True),
        (1, "some other wording", False),
    ],
)
def test_lua_fallback(monkeypatch, returncode, stdout, lua_works):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv[1])
        if argv[1] == "eval" and lua_works:
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(launcher.subprocess, "run", run)
    if lua_works:
        launcher.hyprctl_classic_or_lua(("dispatch", "exec", "x"), "hl.exec_cmd('x')")
    else:
        with pytest.raises(RuntimeError, match="Lua form"):
            launcher.hyprctl_classic_or_lua(("dispatch", "exec", "x"), "hl.exec_cmd('x')")
    assert calls == ["dispatch", "eval"]


def test_incremental_capture_updates_frame():
    ours, theirs = socket.socketpair()
    with ours, theirs:
        frame = bytearray(8)
        theirs.sendall(b"\x00\x00\x00\x01" + struct.pack(">HHHHi", 1, 0, 1, 1, 0) + bytes([9] * 4))
        launcher.capture(ours, 2, 1, frame)
        assert theirs.recv(10)[:2] == b"\x03\x01"
    assert frame == bytearray(4) + bytearray([9] * 4)


def test_mcp_protocol():
    screens = {"agent": {}}
    asked = {"method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    init = launcher.mcp_reply(asked, screens, "")
    assert init["protocolVersion"] == "2025-06-18" and "tools" in init["capabilities"]
    tools = launcher.mcp_reply({"method": "tools/list"}, screens, "")["tools"]
    assert {t["name"] for t in tools} == set(launcher.MCP_TOOLS)
    assert tools[0]["inputSchema"]["properties"]["screen"]["enum"] == ["agent"]
    with pytest.raises(LookupError):
        launcher.mcp_reply({"method": "resources/list"}, screens, "")
    call = {"method": "tools/call", "params": {"name": "click", "arguments": {"screen": "DP-1"}}}
    assert launcher.mcp_reply(call, screens, "")["isError"]


@pytest.mark.parametrize(
    ("name", "arguments", "tail"),
    [
        (
            "click",
            {"x": 5, "y": 6, "double": True},
            ["--button", "left", "--double", "--", "10", "12"],
        ),
        ("type", {"text": "-rf"}, ["--", "-rf"]),
        ("key", {"keys": ["ctrl+l", "Return"]}, ["--", "ctrl+l", "Return"]),
        (
            "scroll",
            {"x": 1, "y": 2, "direction": "down"},
            ["--amount", "3", "--", "2", "4", "down"],
        ),
        (
            "launch",
            {"command": ["foot", "-e", "top"]},
            ["--timeout", "15", "--", "foot", "-e", "top"],
        ),
    ],
)
def test_mcp_call_scales_and_passes_arguments(monkeypatch, name, arguments, tail):
    seen = []
    screen = {"session": "/run/s", "scale": 2, "launched": set()}
    monkeypatch.setattr(launcher, "mcp_screen", lambda screens, name, size: screen)
    window = {"address": "0x1", "x": 100, "y": 50, "width": 640, "height": 400}

    def run(argv, **kwargs):
        seen.append(argv[2:])
        out = json.dumps(window).encode() if name == "launch" else b""
        return SimpleNamespace(returncode=0, stdout=out, stderr=b"")

    monkeypatch.setattr(launcher.subprocess, "run", run)
    reply = launcher.mcp_reply(
        {"method": "tools/call", "params": {"name": name, "arguments": arguments}},
        {"agent": {}},
        "",
    )
    assert "isError" not in reply
    assert seen == [[name, "--session", "/run/s", *tail]]
    if name == "launch":
        assert json.loads(reply["content"][0]["text"])["width"] == 320
        assert screen["launched"] == {"0x1"}


def test_crop_and_shrink():
    frame = bytearray(range(4 * 4 * 4))  # 4x4 pixels, pixel n holds bytes 4n..4n+3
    assert launcher.crop(4, frame, 1, 2, 2, 1) == frame[36:44]
    width, height, small, scale = launcher.shrink(4, 4, frame, (2, 2))
    assert (width, height, scale) == (2, 2, 2)
    assert small == frame[0:4] + frame[8:12] + frame[32:36] + frame[40:44]
    assert launcher.shrink(4, 4, frame, (8, 8)) == (4, 4, frame, 1)


@pytest.mark.parametrize(
    ("replies", "expected"),
    [(["4", "no"], False), (["4", "yes"], True), (["4", ""], True), ([None], True)],
)
def test_locked_fails_closed(monkeypatch, replies, expected):
    answers = iter(replies)

    def run(argv, **kwargs):
        reply = next(answers)
        if reply is None:
            raise launcher.subprocess.CalledProcessError(1, argv)
        return SimpleNamespace(stdout=reply + "\n")

    monkeypatch.setattr(launcher.subprocess, "run", run)
    assert launcher.locked() is expected
