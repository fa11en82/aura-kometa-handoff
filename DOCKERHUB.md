# aura-kometa-handoff

**In short:** you click artwork in AURA, and it stays on your movies and shows in Plex, also after Kometa has run.

It hands the MediUX artwork you pick in [AURA](https://github.com/mediux-team/aura) over to
[Kometa](https://kometa.wiki)'s asset folders, under the names Kometa looks for, so Kometa keeps your choices
instead of putting its own assets back over them.

AURA saves each image under the item's folder name (or its TMDb ID, which this container looks up in Plex). Every
15 minutes it copies the images to the names Kometa looks for (`Alien (1979).jpg`, `Season01.jpg`, …). It also handles
collection images (waiting until Kometa has made the collection), leftovers from an older set (putting Plex's own
image back so they don't stay on screen), and Plex collections AURA creates. Anything it replaces is kept 14 days, and problems are posted to Discord once.

No MediUX YAML to copy into Kometa metadata files and keep up to date: pick a set in AURA, and with AURA's Auto
Download its updates (new title cards, replaced posters) reach Kometa's assets on their own.

**Full documentation, settings and commands:** https://github.com/mediux-team/aura-kometa-handoff

## Quick start

**New to this?** The full documentation explains [every word used here](https://github.com/mediux-team/aura-kometa-handoff#words-used-here)
and has a [slower, step-by-step version](https://github.com/mediux-team/aura-kometa-handoff#quick-start). Never used Docker?
Start with [these basics](https://github.com/fa11en82/helpful-scripts/blob/main/BASICS.md).

**Before you start:** AURA and Kometa must be working already. If one isn't, set it up first:
[AURA's install guide](https://mediux-team.github.io/aura/installation/), [Kometa's install guide](https://kometa.wiki/en/latest/kometa/install/), and
[Kometa's page about assets](https://kometa.wiki/en/latest/kometa/guides/assets/).

1. Add this to your `docker-compose.yml`, and change the folders **on the left** of each `:` to your own. If the file already
   has a `services:` line, leave out the first line. Keep the spaces at the start of the lines.

```yaml
services:
  aura-kometa-handoff:
    image: fa11en82/aura-kometa-handoff:latest      # or ghcr.io/mediux-team/aura-kometa-handoff:latest
    container_name: aura-kometa-handoff
    restart: unless-stopped
    user: "1000:1000"                         # the owner of your Kometa asset folder (ls -ln)
    environment:
      - TZ=Etc/UTC
      - INTERVAL=15m
    volumes:
      - /srv/aura/staging:/aura-staging         # AURA's "Save images locally" folder
      - /srv/kometa/config:/kometa              # Kometa's config folder: config.yml and assets/
      - /srv/aura-kometa-handoff:/data          # its own files (state, protected.txt, replaced/, settings)
```

2. In AURA, turn on **Save images locally** with the name templates from the
[setup steps](https://github.com/mediux-team/aura-kometa-handoff#1-set-up-aura-to-save-images).
3. Run these one at a time, in the folder that holds the compose file:

Start it:
```
docker compose up -d aura-kometa-handoff
```

Check it (every line should say `ok`):
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --check
```

See what it would do, without doing it:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run
```

What it has done:
```
docker logs aura-kometa-handoff
```

Title cards for shows your library numbers differently (DVD order, anime in TVDB order, specials filed as regular
episodes) wait for one line in `episodes.txt` instead of landing on the wrong episode. The README has
[step-by-step help and worked examples](https://github.com/mediux-team/aura-kometa-handoff#special-cases-episodestxt).

## Tags

`latest` (every stable release), `1.8`-style (bug fixes of that version), `1.8.0`-style (exact). `linux/amd64` and `linux/arm64`. The same
image, with the same tags and digest, is on GHCR as `ghcr.io/mediux-team/aura-kometa-handoff`: these are the stable
releases. New versions are tested first as development builds: `develop` (the newest) and
`1.8.6-develop`-style (exact), also on GHCR as `ghcr.io/mediux-team/aura-kometa-handoff:develop`.

Not using Docker? A ZIP for Linux, macOS and Windows is on the
[releases page](https://github.com/mediux-team/aura-kometa-handoff/releases).

<p align="center"><a href="https://github.com/fa11en82"><img src="https://raw.githubusercontent.com/fa11en82/fa11en82/main/assets/f8.png" alt="fa11en82 logo" width="160"></a></p>
