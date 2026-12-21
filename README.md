# hyprdesk-local

An on-demand, localhost-only desktop session launcher for Hyprland using [WayVNC](https://github.com/any1/wayvnc) and [noVNC](https://github.com/novnc/noVNC).

**Status: alpha.** The first milestone works on a single machine. Expect breaking changes before v1.0.0.

## What it does

- Shares exactly one Hyprland output, chosen by name. There is no default output. If that output goes away, the session stops instead of falling back to another one. Viewers cannot resize it.
- Runs in the foreground and listens only on `127.0.0.1`. No root, autostart, or LAN exposure.
- Starts view-only. Mouse and keyboard input need `--allow-input` plus a typed confirmation.
- Requires a random per-session token and checks the browser's Origin header.
- Stops WayVNC and websockify together and removes all session files when it exits.

It wraps existing tools rather than implementing a VNC server. It does not depend on Noctalia or any AI tooling.

## Requirements

- Hyprland, with `hyprctl` on `PATH`
- `wayvnc` 0.10 or newer
- `websockify` 0.13 or newer
- noVNC 1.7 or newer, in `/usr/share/webapps/novnc` or `/usr/share/novnc`; set `HYPRDESK_NOVNC_DIR` to use another location
- Python 3.12 or newer (standard library only)

## Usage

```sh
./hyprdesk-local outputs                      # list output names
./hyprdesk-local share --output NAME          # view-only session
./hyprdesk-local share --output NAME --allow-input
```

`share` prints a single `http://127.0.0.1:PORT/#t=...` URL. Open it in a browser on the same machine. Press Ctrl-C to stop the session. Use `--port N` to pick a fixed port instead of a free one.

With `--allow-input`, the launcher asks you to type the output name before it starts. It refuses to run without an interactive terminal.

## How the session is protected

- WayVNC listens on a Unix socket inside a private session directory (mode 0700) under `$XDG_RUNTIME_DIR`. It runs with `-d` (input disabled) unless you opt in. The view-only flag in the browser is cosmetic. The server-side flag is what blocks input.
- websockify is the only network listener. It binds `127.0.0.1`, accepts only the per-session token from a 0600 file, and rejects WebSocket requests whose Origin is not the session's own page. This blocks other local users who don't know the token, and web pages on other origins in your browser.
- The token travels in the URL fragment, which browsers do not send to servers. The page removes it from the address bar after reading it. It is never passed as a command-line argument, and it is redacted from websockify's log output.
- Traffic between the browser and websockify is unencrypted. It never leaves the loopback interface.

### Limits

- Any process running as your user can already read your screen through Wayland and can read the session directory. This tool does not protect against your own account.
- Anyone who sees the printed URL, or reads your terminal scrollback, can open the session until it stops.
- The selected output may show sensitive information. Close or move private windows before you share it. Bars, docks, and notifications drawn by your desktop shell are captured too.
- With `--allow-input`, the remote pointer and your local mouse drive the same cursor. A remote click that does not move the pointer first lands wherever your local cursor is, which may be on another output. Leave the local mouse alone while someone else has input.

## Development

```sh
ruff check . && ruff format --check .
shellcheck scripts/*.sh scripts/hooks/*
pytest -q
```

The tests do not need a display. Changes land through pull requests into `develop`.
