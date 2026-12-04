# NexPanel Classic UI

**Version 1.1.1** (2026-12-04) — module for NexPanel 1.2.151+ (patch script for 1.2.149–1.2.150)

A frontend patch for NexPanel that replaces the sidebar with an XUI-style top menu and upgrades the Live Streams Status column.

## What it does

- **Desktop top menu.** Dashboard, Content, Business, Access, System, and Account, in the same `max-w-[1700px]` column as the page content, so the first item lines up with the page title. Nested items open as flyouts. Quick Tools and Mass Edit sit at the right end of the nav bar. The header (logo and account actions) uses the same centered box, so the logo lines up with Dashboard.
- **Mobile menu.** An XUI-style accordion panel under the top bar, with a large hamburger control immediately after the logo.
- **Live Streams Status.** XUI-style uptime (`02h 31m 42s`). Colour follows the panel’s existing Online yellow/orange thresholds (default: last 3 hours, yellow from 2 restarts, orange/red from 5). An orange “!” appears when there are restarts or failed connection attempts. Click the badge to open the restart history.

- **Theme picker** — a *Theme* section on the My Account page with full-look presets: Default, Midnight Neon, X Classic, Tron and Blade Runner. Each restyles backgrounds (CSS/SVG only, no external images), sidebar, header, cards, buttons, inputs, tables and borders without changing the layout. The choice is stored per browser and applied before the first render; animations stop with `prefers-reduced-motion`.

## Install (NexPanel 1.2.151 or later: module)

NexPanel Classic UI is now a regular NexPanel module (module API 3). It changes the panel through the module API, never
its files, so it stays after every panel update.

In **System > Modules > Install a module**, paste:

```
https://github.com/Voxiatech/nexpanel-classic-ui/tree/main/module
```

Review the safety check (the module's `panel_ui` script is listed as a point to check, which is normal for a look module) and confirm.
The module id is `classic_ui`, the same as the Module market version, so it upgrades that one in place.

**Themes (1.1.0).** Account > My Account gets a **Theme** card: Default, Midnight Neon, X Classic, Tron and Blade Runner.
The choice is kept in the browser and applied instantly; animated backgrounds respect "reduce motion".

**Back to the panel's own look.** Turn the module off (or remove it) in System > Modules: the top menu, Status column and
themes are gone at once. If the panel cannot be used, open `/modules?np_safe=1`.

## Legacy patch script (NexPanel before 1.2.151)

`nexpanel-classic-ui.py` rewrites the panel's frontend bundle and must be rerun after each update. It is kept only for
panels older than 1.2.151; on 1.2.151 or later use the module above instead.

### Requirements

- NexPanel 1.2.x (developed and tested against 1.2.149)
- Python 3
- Root (or write access to the NexPanel web root) on the panel host

### Install

On the NexPanel host:

```bash
curl -O https://raw.githubusercontent.com/Voxiatech/nexpanel-classic-ui/main/nexpanel-classic-ui.py && sudo python3 nexpanel-classic-ui.py
```

The script is idempotent: if the current bundle is already patched, it prints `already patched` and writes nothing. Before changing anything, it backs up `index.html` and the current JavaScript bundle as `*.bak-<timestamp>`. If the panel JavaScript no longer matches the expected anchors (for example after a major NexPanel change), it exits with an error and does not write any files.

The default web root is `/opt/nexpanel/web`. To use another path:

```bash
sudo python3 nexpanel-classic-ui.py --web-dir /opt/nexpanel/web
```

### After a NexPanel update

NexPanel updates replace the frontend bundle, which removes this patch. Re-run the same command after every update:

```bash
sudo python3 nexpanel-classic-ui.py
```

### Revert

Restore the timestamped `index.html` backup created just before the patch was applied:

```bash
sudo cp /opt/nexpanel/web/index.html.bak-YYYYMMDD-HHMMSS /opt/nexpanel/web/index.html
```

Use the timestamp the script printed, or the most recent `index.html.bak-*` if you are unsure. The pre-patch JavaScript bundle is also saved as `assets/<bundle>.bak-<timestamp>`.

### Why this is a bundle patch, not a NexPanel module

NexPanel can install add-on modules: their own pages, a menu entry, dashboard widgets, and buttons or tabs on Lines. That module API cannot currently replace the main menu (sidebar / header) or the Live Streams Status column, so these UI changes patch the frontend JavaScript bundle and must be reapplied after a panel update.

A useful hook would let a module replace or wrap:

1. the top-level layout (the sidebar and header), and
2. the Live Streams Status cell renderer,

without editing the bundled JavaScript. With those two extension points, this project could ship as a regular NexPanel module.

## License

[GNU Affero General Public License v3.0](LICENSE)

## Changelog

- **1.1.1** (2026-12-04): the module (folder `module/`) is included in the release, so the panel finds it from the release tag.
- **Module 1.1.0**: theme picker (Default, Midnight Neon, X Classic, Tron, Blade Runner) added to the module `classic_ui` (based on the module 1.0.0 rebuilt by the NexPanel author).

- **1.1.0** (2026-12-04): new independent feature, the Theme picker on the My Account page (5 full-look presets, frontend only, stored in the browser). Skipped with a message if its anchor is missing; the other features are unaffected.
- **1.0.1** (2026-12-04): works on NexPanel 1.2.150 (v1.0.0 safe-failed there). No longer depends on minified function/variable names: anchors are stable strings (`data-testid` values, CSS class strings, route paths, React Router error messages) matched by regexes that capture the minified identifiers of the current build. Each feature (status badge, desktop menu, mobile menu) is applied independently: if one no longer matches it is skipped with a clear message and the others are still applied; if nothing matches, nothing is written. Fixed the 48 px hamburger showing on desktop. Added `--dry-run` and a Node.js syntax check of the patched bundle (when `node` is installed).
- **1.0.0** (2026-12-04): first public release: XUI-style desktop top menu, mobile accordion menu, uptime Status column with restart history.
