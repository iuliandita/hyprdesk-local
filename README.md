# hyprdesk-local

An on-demand, localhost-only desktop session launcher for Hyprland using [WayVNC](https://github.com/any1/wayvnc) and [noVNC](https://github.com/novnc/noVNC).

**Status: alpha.** The first milestone works on a single machine. Expect breaking changes before v1.0.0.

## What it does

- Shares exactly one Hyprland output, chosen by name, or a new empty output that exists only for the session. There is no default output. If that output goes away, the session stops instead of falling back to another one. Viewers cannot resize it.
- Runs in the foreground and listens only on `127.0.0.1`. No root, autostart, or LAN exposure.
- Starts view-only. Mouse and keyboard input need `--allow-input` plus a typed confirmation.
- Gives agents a command-line way in: screenshots as PNG, pointer and keyboard commands, and JSON output.
- Requires a random per-session token and checks the browser's Origin header.
- Stops WayVNC and websockify together and removes all session files when it exits.

It wraps existing tools rather than implementing a VNC server. It does not depend on Noctalia or any AI tooling.

## Requirements

- Hyprland, with `hyprctl` on `PATH`
- `wayvnc` 0.10 or newer
- `websockify` 0.13 or newer
- noVNC 1.7 or newer, in `/usr/share/webapps/novnc` or `/usr/share/novnc`; set `HYPRDESK_NOVNC_DIR` to use another location
- Python 3.12 or newer (standard library only)

## Install

```sh
git clone https://github.com/iuliandita/hyprdesk-local.git
ln -s "$PWD/hyprdesk-local/hyprdesk-local" ~/.local/bin/hyprdesk-local
```

## Usage

```sh
hyprdesk-local outputs                        # list output names (--json for one object per line)
hyprdesk-local share --output NAME            # view-only session of an existing output
hyprdesk-local share --output NAME --allow-input
hyprdesk-local share --headless               # a new empty 1920x1080 output for this session
hyprdesk-local share --headless 1280x720 --allow-input
```

`share` prints a single `http://127.0.0.1:PORT/#t=...` URL, or one JSON line with `--json`. Open the URL in a browser on the same machine. Press Ctrl-C to stop the session. Use `--port N` to pick a fixed port instead of a free one.

With `--allow-input`, the launcher asks you to type the output name (or `headless`) before it starts. Without a terminal, pass the same word with `--confirm NAME`; anything else is refused.

`--headless` creates a virtual output named `HYPRDESK-...` at scale 1, shares it, and removes it when the session stops. It starts empty: move a window to it, or start one on its workspace. Your real monitors are never captured.

### Agents

While a session runs, these commands talk to it directly over its private socket, without a browser:

```sh
hyprdesk-local sessions                       # running sessions, one JSON object per line
hyprdesk-local screenshot shot.png            # full-size PNG of the shared output; - for stdout
hyprdesk-local click 960 540                  # also --button right, --double
hyprdesk-local move 100 200
hyprdesk-local drag 100 200 400 200
hyprdesk-local scroll 960 540 down --amount 5
hyprdesk-local type 'hello, world'
hyprdesk-local key ctrl+l Return super+1
hyprdesk-local launch -- firefox --new-window  # start a program on the shared output's workspace
```

Coordinates are 0-based pixels of the screenshot. Pointer, keyboard, and `launch` commands are refused unless the session was started with `--allow-input`. With several sessions running, pick one with `--session`, giving its directory or output name from the `sessions` output. Exit status 0 means the events were delivered.

`type` and `key` go to the window on the shared output that was focused last (the one last clicked, for example), and are refused if there is none. Hyprland has one keyboard focus, so every input command takes it from you for a moment and then gives it back to the window you had focused. `type` accepts printable ASCII only, because WayVNC types through a US keymap and drops what it cannot produce.

`launch` waits for a new window on the shared output and prints it as JSON, with its position and size in screenshot pixels. If none appears there, it fails and names any new windows that opened elsewhere. It works with both the classic config and a Lua config (`hyprland.lua`), where `hyprctl keyword` and `hyprctl dispatch` are not available.

A typical agent session:

```sh
(umask 077; hyprdesk-local share --headless --allow-input --confirm headless --json > session.json) &
hyprdesk-local launch -- firefox
hyprdesk-local screenshot shot.png            # look, then act
hyprdesk-local type 'hello'
```

When a headless session stops, Hyprland moves the windows left on its workspace to one of your monitors.

### MCP server

`hyprdesk-local mcp` gives an MCP client (Claude Code, Codex, the ChatGPT desktop app's Codex, OpenCode, and others) computer use over stdio, with input enabled. Registering the server is the opt-in. Sharing stops when the client disconnects or the server is killed.

- Without options, agents get the agent screen: a new headless output of their own (1280x800; `--size WxH` to change), created on the first tool call. Your monitors are not shared. When it stops, the windows the agent launched there are closed.
- With `--output NAME` (repeatable), agents get those monitors of yours instead, shared with you: they see what you see and control the same pointer and keyboard focus. Every tool takes a `screen` argument to pick one.

The tools are `screenshot` (the screen as an image; `region` zooms in to read small text), `click`, `move`, `drag`, `scroll`, `type`, `key`, `launch`, `live_view` (a localhost URL with a live view, for agents that control a browser), and `stop`. Screenshots larger than 1280x800 are scaled down to fit, because models shrink large images anyway and then misplace their clicks; coordinates in the tools are pixels of the scaled screenshot and are mapped back.

```sh
claude mcp add --scope user hyprdesk -- hyprdesk-local mcp                    # agent screen
claude mcp add --scope user hyprdesk -- hyprdesk-local mcp --output DP-1      # your monitor
codex mcp add hyprdesk -- hyprdesk-local mcp
```

Codex asks before every MCP tool call, and `codex exec` refuses them. To let it work unattended, add `default_tools_approval_mode = "approve"` under `[mcp_servers.hyprdesk]` in `~/.codex/config.toml`. The ChatGPT desktop app's Codex reads the same file.

Use the absolute path to `hyprdesk-local` if the client does not have `~/.local/bin` on its `PATH`. If the client was started outside the Hyprland session, without `XDG_RUNTIME_DIR`, `WAYLAND_DISPLAY`, or `HYPRLAND_INSTANCE_SIGNATURE`, the server finds the running Hyprland on its own, as long as there is only one.

Browsers and other programs that keep one instance per user may join your running copy, with your logins, and open on your screen. The `launch` tool tells agents to start them with a separate, empty profile.

To use the browser view from another machine, forward the port over SSH with the same local port, since the page checks its own origin: `ssh -L PORT:127.0.0.1:PORT HOST`.

## How the session is protected

- WayVNC listens on a Unix socket inside a private session directory (mode 0700) under `$XDG_RUNTIME_DIR`. It runs with `-d` (input disabled) unless you opt in. The view-only flag in the browser is cosmetic. The server-side flag is what blocks input.
- websockify is the only network listener. It binds `127.0.0.1`, accepts only the per-session token from a 0600 file, and rejects WebSocket requests whose Origin is not the session's own page. This blocks other local users who don't know the token, and web pages on other origins in your browser.
- The token travels in the URL fragment, which browsers do not send to servers. The page removes it from the address bar after reading it. It is never passed as a command-line argument, and it is redacted from websockify's log output.
- Traffic between the browser and websockify is unencrypted. It never leaves the loopback interface.
- The agent commands connect to WayVNC's Unix socket directly. That needs no token, since only your user can open the session directory.

### Limits

- Any process running as your user can already read your screen through Wayland and can read the session directory. This tool does not protect against your own account.
- Anyone who sees the printed URL, or reads your terminal scrollback, can open the session until it stops.
- The selected output may show sensitive information. Close or move private windows before you share it. Bars, docks, and notifications drawn by your desktop shell are captured too, and a bar on a headless output can show the title of the window you have focused elsewhere.
- With `--allow-input`, the remote pointer and your local mouse drive the same cursor. A remote click that does not move the pointer first lands wherever your local cursor is, which may be on another output. Leave the local mouse alone while someone else has input. After an agent clicks on a headless output, your cursor stays there until you move it back.
- Input on the shared output briefly takes keyboard focus from you. Keys you press in that moment go to the agent's window, and a fullscreen game may notice the focus change. `type` and `key` check focus right before sending, but it can still move between the check and the keystroke. Hyprland also does not report keyboard focus held by a shell panel or launcher (a layer surface) on another output.
- The agent commands refuse input while the screen is locked, so keys never reach the lock screen's password field. They read the lock state from systemd-logind (`LockedHint` on your graphical session), which your lock screen must set; hyprlock and Noctalia do. If the state cannot be read, input is refused.
- WayVNC 0.10.2 can crash when clients repeatedly hang up right after connecting. The session then stops cleanly.

## Development

```sh
ruff check . && ruff format --check .
shellcheck scripts/*.sh scripts/hooks/*
pytest -q
```

The tests do not need a display. Changes land through pull requests into `develop`.
