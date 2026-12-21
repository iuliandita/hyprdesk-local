# Acceptance run

A manual check on a real Hyprland session. Keep results, screenshots, and output names out of the repository.

## Prepare

1. Pick an output that shows nothing private, and move every other window off it. Desktop shell bars, docks, and notifications on that output are captured too.
2. On that output, open `tests/fixtures/click-target.html` in a browser window and make it fullscreen. It counts clicks and shows the last key pressed.
3. Note the current listeners: `ss -ltnp`.

## View-only (default)

1. Run `./hyprdesk-local share --output NAME` in a terminal on a different output.
2. Open the printed URL in a browser on the same machine. The status line should say `connected`, and the click target should be visible and update live.
3. Confirm the address bar no longer contains `#t=`.
4. In the viewer, click the button and press a key. The counter and the last key on the real output must not change.
5. `ss -ltnp` shows exactly one new listener, on `127.0.0.1`, owned by websockify.
6. Press Ctrl-C in the launcher terminal. The viewer shows `disconnected`.

## Input opt-in

1. Run `./hyprdesk-local share --output NAME --allow-input` and type the output name when asked.
2. Open the new URL. Keep the local mouse still: it shares the cursor with the viewer. Move to the button in the viewer and click it: the counter on the real output increases. Press a key: the last key updates.
3. Press Ctrl-C.

## After stopping

1. `ss -ltnp` matches the list from before the run.
2. `ls "$XDG_RUNTIME_DIR" | grep hyprdesk` prints nothing.
3. `pgrep -a -u "$USER" -f 'wayvnc|websockify'` prints nothing from the session.
4. Reloading the old URL fails to connect.
