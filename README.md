# NexPanel Classic UI

**Français :** Ce patch applique une interface inspirée de XUI à NexPanel : menu supérieur (Dashboard, Content, Business, Access, System, Account), Quick Tools et Mass Edit à droite, menu mobile en accordéon avec un grand bouton hamburger à côté du logo, et une colonne Status qui affiche le temps de fonctionnement (couleur selon le nombre de redémarrages ; un clic ouvre l’historique). Licence AGPL-3.0. Mode d’emploi ci-dessous.

A frontend patch for NexPanel that replaces the sidebar with an XUI-style top menu and upgrades the Live Streams Status column.

## What it does

- **Desktop top menu.** Dashboard, Content, Business, Access, System, and Account, in the same `max-w-[1700px]` column as the page content, so the first item lines up with the page title. Nested items open as flyouts. Quick Tools and Mass Edit sit at the right end of the nav bar. The header (logo and account actions) uses the same centered box, so the logo lines up with Dashboard.
- **Mobile menu.** An XUI-style accordion panel under the top bar, with a large hamburger control immediately after the logo.
- **Live Streams Status.** XUI-style uptime (`02h 31m 42s`). Colour follows the panel’s existing Online yellow/orange thresholds (default: last 3 hours, yellow from 2 restarts, orange/red from 5). An orange “!” appears when there are restarts or failed connection attempts. Click the badge to open the restart history.

## Screenshots

Desktop top menu (Quick Tools and Mass Edit on the right):

![Desktop top menu](screenshots/desktop-top-menu.png)

Content dropdown and flyout:

![Content dropdown](screenshots/content-dropdown.png)

Live Streams, including the Status column (uptime is shown for online streams; disabled streams keep the panel’s Disabled badge):

![Live Streams](screenshots/live-streams.png)

Mobile menu open, and the hamburger next to the logo:

![Mobile menu](screenshots/mobile-menu.png)
![Mobile hamburger](screenshots/mobile-hamburger.png)

## Requirements

- NexPanel 1.2.x (developed and tested against 1.2.149)
- Python 3
- Root (or write access to the NexPanel web root) on the panel host

## Install

On the NexPanel host:

```bash
curl -O https://raw.githubusercontent.com/Voxiatech/nexpanel-classic-ui/main/nexpanel-classic-ui.py && sudo python3 nexpanel-classic-ui.py
```

The script is idempotent: if the current bundle is already patched, it prints `already patched` and writes nothing. Before changing anything, it backs up `index.html` and the current JavaScript bundle as `*.bak-<timestamp>`. If the panel JavaScript no longer matches the expected anchors (for example after a major NexPanel change), it exits with an error and does not write any files.

The default web root is `/opt/nexpanel/web`. To use another path:

```bash
sudo python3 nexpanel-classic-ui.py --web-dir /opt/nexpanel/web
```

## After a NexPanel update

NexPanel updates replace the frontend bundle, which removes this patch. Re-run the same command after every update:

```bash
sudo python3 nexpanel-classic-ui.py
```

## Revert

Restore the timestamped `index.html` backup created just before the patch was applied:

```bash
sudo cp /opt/nexpanel/web/index.html.bak-YYYYMMDD-HHMMSS /opt/nexpanel/web/index.html
```

Use the timestamp the script printed, or the most recent `index.html.bak-*` if you are unsure. The pre-patch JavaScript bundle is also saved as `assets/<bundle>.bak-<timestamp>`.

## Why this is a bundle patch, not a NexPanel module

NexPanel can install add-on modules: their own pages, a menu entry, dashboard widgets, and buttons or tabs on Lines. That module API cannot currently replace the main menu (sidebar / header) or the Live Streams Status column, so these UI changes patch the frontend JavaScript bundle and must be reapplied after a panel update.

A useful hook would let a module replace or wrap:

1. the top-level layout (the sidebar and header), and
2. the Live Streams Status cell renderer,

without editing the bundled JavaScript. With those two extension points, this project could ship as a regular NexPanel module.

## License

[GNU Affero General Public License v3.0](LICENSE)
