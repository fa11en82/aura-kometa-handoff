# Changelog

## 1.9.0 (2026-12-30)

- **Placeholders (new, off by default):** AURA 1.4.4 stopped downloading an image again when only the video file changed, but only if the image it saved is still in its save folder. The hand-off deletes images from there, so AURA downloaded them again after every file change, rename or move to another drive. With `placeholders = on` the hand-off leaves a tiny file (45 bytes, no picture) in place of each image. AURA sees the image as saved; new versions on MediUX still come in as before. On the first run it also makes one for every image AURA has saved that is already in Kometa's folder. Turn it off for one run before you go back to an older version. See [Placeholders](README.md#placeholders-no-repeat-downloads).
- With `--loop` (the Docker image), files you add to or remove from Kometa's asset folder yourself are noticed on the next run, instead of after a restart.
- The log says how many handed-off files were `cleared` from staging (was: `deleted`).

## 1.8.8 (2026-12-27)

Documentation only; the script works the same as 1.8.7.

- Documentation reworded for beginners: a list of the words used, a slower quick start, where each file goes, and one command per box, so the copy button copies just that command.

## 1.8.7 (2026-12-27)

- **Standalone images are kept:** AURA can save a single image for one spot of an item next to its set, such as one title card or season poster by another creator. Leftover cleanup only looked at the saved set, so a standalone image the set has no image for was moved to `replaced/` the next time something of that item came in. It now reads AURA's saved standalone images too and leaves them alone. A standalone title card doesn't make the set count for its season, so your own specials stay as well. Images removed this way are in `replaced/<date>/` for 14 days. AURA versions without standalone images work as before.
- README: new section on standalone images and on using one image from another set without taking the type away from the set you have.

## 1.8.6 (2026-12-25)

- **Development builds say so:** builds from the development repository are named `X.Y.Z-develop` in the log, `--version` and `--check`, and have the image tags `develop` (the newest) and `X.Y.Z-develop`. Stable builds (MediUX's repository) show just `X.Y.Z`, and `latest` there is the newest stable version. Nothing else changed.

## 1.8.5 (2026-12-25)

- **Leftover cleanup no longer removes title cards placed by `episodes.txt`:** when only another image of the show came in (its logo, square art or background, say), the cards an `episodes.txt` line had put under other numbers looked like leftovers and were moved to `replaced/`. For a show with a line, title cards and season images are now only cleaned up in a run that brings the whole set. Cards removed this way are in `replaced/<date>/` for 14 days: copy them back under their old names, without the date in brackets.

## 1.8.4 (2026-12-24)

- `--check`: a missing Kometa assets folder now says it doesn't exist and what to check (the path, or the `/kometa` mount in Docker), instead of "isn't writable".
- A single run (`--once`, or no option outside Docker) is never silent: it ends with `not set up yet: ...` when the assets folder or the Plex url/token is missing, or `done: nothing new in AURA's staging folder` when there was nothing to do.

## 1.8.3 (2026-12-24)

- **Docker Hub carries the stable releases:** `fa11en82/aura-kometa-handoff` is now the same image as
  `ghcr.io/mediux-team/aura-kometa-handoff` (same tags and digest). Development builds are on
  `ghcr.io/fa11en82/aura-kometa-handoff` only. The script itself is unchanged.

## 1.8.2 (2026-12-24)

- **Stable releases move to the [MediUX team's repository](https://github.com/mediux-team/aura-kometa-handoff):** use
  `ghcr.io/mediux-team/aura-kometa-handoff`. New versions are built and tested in the development repository
  (`ghcr.io/fa11en82/aura-kometa-handoff`, Docker Hub `fa11en82/aura-kometa-handoff`) first and move to MediUX's once
  they're known good. The script itself is unchanged from 1.8.1. README, Docker Hub page and compose example updated.
- The release workflow pushes to Docker Hub only when the repository has a `DOCKERHUB_TOKEN` secret (GHCR only otherwise).

## 1.8.1 (2026-12-23)

- **`tmdb` lines in `episodes.txt`:** a title card for a TMDb episode the library doesn't have (yet) is no longer copied by its number. It landed on whatever episode Plex has under that number, and could push out the card that belongs there (a set with shorts the library doesn't have yet put them on other specials). It is now left unused, like `= skip`. A card for an episode TMDb doesn't list still goes by its number.
- **Collection names with `/`, `:` and the like:** a new collection asset is named exactly as Kometa names it: the characters are removed and the spaces around them kept (`Alien / Predator` → `Alien  Predator`, two spaces). Two spaces were made one, so Kometa didn't find the image. `Collections/<name>` lines in `protected.txt` use the same name.

## 1.8.0 (2026-12-18)

- **Leftovers in Plex** (`leftovers_in_plex`, default `reset`): a leftover removed from Kometa's folder used to keep showing in Plex, since Kometa had uploaded it and does nothing once the asset is gone. Now Plex's own image (the agent's, else another from the metadata source, else an episode's video frame) is selected for that poster, background, logo, season or title card. Only when Plex shows an upload; uploads are never deleted. A Plex error is retried on later runs; an image with nothing of Plex's own to go back to is posted to Discord.
- `--reset-plex IMAGE…` does the same by hand, for images removed by older versions or by you (names as in `protected.txt`; `--dry-run` shows the pick). It refuses images whose asset is still in Kometa's folder.
- `--check` shows the setting. README: how it works and how to fix a removed image that still shows.

## 1.7.1 (2026-12-16)

- `--fix-episodes` leaves images listed in `protected.txt` alone (it would have moved a hand-made card on a protected episode), and skips a show the hand-off already placed through its `episodes.txt` line since AURA's last download, so running it twice can't shift cards again.
- `--fix-episodes` holds the run lock (no overlap with a scheduled run), its dry-run count matches the moves it lists, and a re-sorted show is checked again for images AURA skipped, which the next run fetches.

## 1.7.0 (2026-12-16)

- AURA's default season background names (`season1-backdrop`, `season-specials-backdrop`) are accepted; `--check` flags AURA name templates the hand-off can't read.
- **Images AURA skips** (`fetch_skipped`, on): AURA saves a title card only when Plex has an episode with that number, so shows Plex splits differently (anime) lost cards. The hand-off fetches them from MediUX under their TMDb numbers; Auto Download sets are rechecked when Plex adds episodes.
- Episode matching fills a single unmatched episode between two matched neighbours (an air date off by a week).
- **Special cases (episode matching):** before copying season and episode images, the hand-off checks where each one
  belongs in Plex (TMDb episode ID; air date, and title, for anime libraries using the TVDB agent). Shows whose set
  numbering doesn't match the library (DVD order, TVDB order, specials that are regular episodes) or whose set title
  names an order wait in staging and are posted once to Discord with both layouts. One line in the new
  `episodes.txt` says how they go (`number`, `tmdb`, `skip`, `S00E01-S00E03 = S01E12-S01E14`, `Season01 = Season02`,
  optionally per MediUX set). Needs a TMDb API key (`[tmdb] apikey`, or Kometa's); TMDb episode lists are cached 7
  days in `<data>/cache`. `episode_matching = off` copies by number as before.
- `--fix-episodes` (with `--dry-run` to list): re-sorts cards an older version placed by number, for shows with an
  `episodes.txt` line, and lists special cases without one.
- **Folder-name staging:** a staging folder named after the item's media folder (AURA's `{{FolderName}}`) is used as
  is. Editions by ID: `<TMDb ID>-<edition>` (or `<ID>-` for the item without one).
- **New image types (AURA 1.1.2):** logo, square art and season backdrops for movies and shows, logo and square art
  for collections, under Kometa's names (`logo`, `square`, `Season01_background`). AURA's thumb is left alone (Kometa
  has no thumb asset). Staged `backdrop`, `clearlogo`, `square_art` are accepted as aliases.
- **Leftovers:** only image types taken from a saved set are cleaned; a type selected but not in the set yet (AURA's
  "Future" line) is kept; title cards only in the seasons the set covers. Before, a poster-only set removed the
  existing background, and a title-card set the poster.
- `--check` shows episode matching (TMDb answers) and `episodes.txt`.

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
