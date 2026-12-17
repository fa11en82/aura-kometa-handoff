# Changelog

## 1.6.0 (2026-12-16)
- `discord_webhook = aura` (`HANDOFF_DISCORD_WEBHOOK=aura`): posts to AURA's own Discord channel, the webhook of
  AURA's enabled Discord notification, read from `aura_db` on every run (so a change in AURA is picked up); Kometa's
  webhook if AURA has none. `--check` shows where the webhook comes from.

## 1.5.0 (2026-12-16): its own repo and Docker image
- Docker image `ghcr.io/fa11en82/aura-kometa-handoff` (amd64, arm64): runs every `INTERVAL` (default 15 minutes),
  stops straight away on `docker stop`, healthcheck (unhealthy when no run finished for two intervals).
- Every setting can be an environment variable (`HANDOFF_<SETTING>`, `HANDOFF_PLEX_URL`/`_TOKEN`, `HANDOFF_LIBRARIES`);
  they win over `aura-handoff.ini`. Settings are read again on every run.
- New options: `--loop`, `--once`, `--health`.
- Moved from kometa-base to this repo; the ZIP is attached to each release.
- Windows: runs without Docker (file lock, paths, text encoding fixed), `aura-handoff.bat` for Task Scheduler,
  Windows steps in the README; tested on Windows in CI.

## 1.4.0 (2026-12-16)
- A staging top folder is a Plex library by its name or by one of its root folder names (AURA's `{{LibraryFolderName}}`);
  collection matching prefers the collection's own library.
- Newest wins when AURA saved the same image twice in one go.
- Images in no library or collection folder are reported once.
- `hold_hours` (default 24): images that can't be placed are then moved to `replaced/<date>/Unplaced/`.
- Collection images whose collection doesn't exist yet wait in staging with no time limit.
- `aura_collections = delete` (optional): Plex collections AURA creates are ignored and deleted; their items'
  Collection field is unlocked.

## 1.3.0 (2026-12-15)
- Staging files are deleted as soon as they're handed off (`staging_days = 0`).
- Optional leftover cleanup from AURA's database (`aura_db`).

## 1.2.0 – 1.2.2 (2026-12-15)
- Collection images from AURA 1.1.0; names matched against every Plex library; folder names tried as names first.

## 1.1.0 – 1.1.1 (2026-12-15)
- Ready for collection images.

## 1.0 (2026-12-12)
- First version, in kometa-base.
