# aura-kometa-handoff

Hands the MediUX artwork you pick in [AURA](https://github.com/mediux-team/aura) over to
[Kometa](https://kometa.wiki)'s asset folders, under the names Kometa looks for, so Kometa keeps your choices
instead of putting its own assets back over them.

AURA saves each image by TMDb ID. Every 15 minutes this container asks Plex which item has that ID and what its
folder is called, and copies the image to that name (`Alien (1979).jpg`, `Season01.jpg`, …). It also handles
collection images (waiting until Kometa has made the collection), leftovers from an older set, and Plex
collections AURA creates. Anything it replaces is kept 14 days, and problems are posted to Discord once.

**Full documentation, settings and commands:** https://github.com/fa11en82/aura-kometa-handoff

## Quick start

```yaml
services:
  aura-kometa-handoff:
    image: fa11en82/aura-kometa-handoff:latest      # or ghcr.io/fa11en82/aura-kometa-handoff:latest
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

In AURA, turn on **Save images locally** with names by TMDb ID (the
[setup steps](https://github.com/fa11en82/aura-kometa-handoff#1-set-up-aura-to-save-images) show the templates). Then:

```
docker compose up -d aura-kometa-handoff
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --check     # every line should say ok
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run   # what it would do
docker logs aura-kometa-handoff
```

## Tags

`latest` (every release), `1.6`-style (bug fixes of that version), `1.6.0`-style (exact). `linux/amd64` and `linux/arm64`. The same
image, with the same tags and digest, is on GHCR as `ghcr.io/fa11en82/aura-kometa-handoff`.

Not using Docker? A ZIP for Linux, macOS and Windows is on the
[releases page](https://github.com/fa11en82/aura-kometa-handoff/releases).
