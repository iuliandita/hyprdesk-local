# hyprdesk-local

An on-demand, localhost-only desktop session launcher for Hyprland using [WayVNC](https://github.com/any1/wayvnc) and [noVNC](https://github.com/novnc/noVNC).

**Status: planning.** There is no launcher or release yet.

## First milestone

- List Hyprland outputs and require an explicit choice of one monitor.
- Start a foreground session that listens only on loopback. No root, autostart, or LAN exposure.
- Open the selected monitor in a local browser. Start in view-only mode and require an explicit opt-in for mouse and keyboard input.
- Stop both processes and remove temporary session files when the launcher exits.
- Test on a harmless window: verify the display, opt in to a click, then check that no listener remains after shutdown.

The launcher will wrap existing tools rather than implement a VNC server. No Noctalia or ChatGPT integration is required.

## Privacy

The selected monitor may display sensitive information. Loopback prevents direct network access, but does not by itself protect a session from other local processes or accounts. Session-scoped access controls are part of the design. Don't expose the VNC or web endpoint beyond the local machine.
