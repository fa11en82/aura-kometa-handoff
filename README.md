# AURA → Kometa hand-off

`aura-kometa-handoff.py` lets you pick artwork in [AURA](https://github.com/mediux-team/aura) (MediUX posters,
backgrounds, season posters and title cards) and keep it in the asset folders of **[Kometa](https://kometa.wiki)**, so Kometa
applies it and keeps applying it. It works with any Kometa setup that uses assets. It runs as its own small Docker container
(`ghcr.io/mediux-team/aura-kometa-handoff`), or as a plain Python script.

**In short:** you click artwork in AURA, and it stays on your movies and shows in Plex, also after Kometa has run.

**New to this?** Read [Words used here](#words-used-here), then follow the [Quick start](#quick-start) from top to bottom.
Never used Docker or typed commands on a server? Start with [these basics](https://github.com/fa11en82/helpful-scripts/blob/main/BASICS.md).
Every grey box has a **copy button** in its top right corner.

- [Install](#install): [Docker](#docker-recommended), [without Docker](#without-docker), [Windows](#windows)
- [Words used here](#words-used-here)
- [Quick start](#quick-start)
- [How and why it was developed](#how-and-why-it-was-developed)
- [How it works](#how-it-works)
- [What you need](#what-you-need)
- [Setup](#setup): [1. AURA](#1-set-up-aura-to-save-images), [2. the folders](#2-the-folders),
  [3. settings](#3-settings), [4. test](#4-test-it), [5. schedule](#5-how-often-it-runs)
- [Commands](#commands): [options](#options), [one-off use](#one-off-use), [scheduled use](#scheduled-use),
  [environment variables](#environment-variables), [everyday tasks](#everyday-tasks)
- [Special cases: episodes.txt](#special-cases-episodestxt): [the message](#what-the-message-looks-like),
  [step by step](#deciding-what-to-write-step-by-step), [the line](#the-line-part-by-part),
  [worked examples](#worked-examples), [images AURA skips](#images-aura-skips)
- [Collections (new in AURA 1.1.0)](#collections-new-in-aura-110): [waiting for a collection](#waiting-for-a-collection),
  [collections AURA creates](#collections-aura-creates)
- [Leftovers from an older set](#leftovers-from-an-older-set): [leftovers in Plex](#leftovers-in-plex)
- [Standalone images, and images from more than one set](#standalone-images-and-images-from-more-than-one-set)
- [Protecting your own artwork](#protecting-your-own-artwork)
- [Should AURA also change Plex?](#should-aura-also-change-plex)
- [Placeholders: no repeat downloads](#placeholders-no-repeat-downloads)
- [Files it keeps](#files-it-keeps)
- [Troubleshooting](#troubleshooting)
- [How releases are tested and promoted](#how-releases-are-tested-and-promoted)
- [Questions and feedback](#questions-and-feedback)

## Words used here

| Word | Meaning |
|---|---|
| **Plex** | The program that shows your movies and shows on your TV |
| **[MediUX](https://mediux.io)** | A website where people share artwork for movies and shows |
| **AURA** | An app where you browse that artwork and pick what you like for your own library. [What it is](https://mediux-team.github.io/aura/), [how to use it](https://mediux-team.github.io/aura/how-to-use/) |
| **Kometa** | A program that runs once a day, makes collections in Plex and sets artwork. [What it is](https://kometa.wiki/en/latest/) |
| **Set** | Artwork by one creator that belongs together, such as the posters and title cards of one show |
| **Title card** | The picture of one episode. **Background** (or backdrop): the large picture behind a movie or show |
| **Asset** | An image file in Kometa's `assets` folder. Kometa puts it on the item with the same name. [Kometa's page about assets](https://kometa.wiki/en/latest/kometa/guides/assets/) |
| **Staging folder** | The folder where AURA drops its images, and where this tool picks them up |
| **Library** | A group in Plex, such as Movies or TV Shows |
| **TMDb** | An online movie and TV database. Each movie and show has a number there, its **TMDb ID** |
| **Container** | An app that runs in its own box in Docker. **Compose file** (`docker-compose.yml`): the text file that lists your containers |
| **Host** | The computer or server that Docker runs on |
| **Log** | The list of messages a program writes about what it did |
| **Dry run** | It shows what it would do and changes nothing |
| **S01E02** | Season 1, episode 2. Season 0 (`S00`) holds the specials |

## Quick start

These steps take about 15 minutes. Each one says what you should see before going on.

You need Plex, AURA and Kometa to be working already. If one isn't, set it up first:

| Program | Set it up | Is it working? |
|---|---|---|
| **AURA** | [AURA's install guide](https://mediux-team.github.io/aura/installation/) | You can open AURA in your browser and see your own movies and shows |
| **Kometa** | [Kometa's install guide](https://kometa.wiki/en/latest/kometa/install/) | It has run at least once without errors, and you know where its `config.yml` is |
| **Kometa's assets** | [Kometa's page about assets](https://kometa.wiki/en/latest/kometa/guides/assets/) | `config.yml` has a line that starts with `asset_directory:` |

1. **Tell AURA to save the images it applies.** In AURA's settings, turn on *Save images locally* ([AURA's page about its
   settings](https://mediux-team.github.io/aura/config/)). Path: a
   folder AURA can write to (for example `/aura-staging` inside AURA's container). Name templates: copy them from the
   [table in step 1](#1-set-up-aura-to-save-images) (the left column, `{{FolderName}}`).
   *You should see:* after you save any poster in AURA, a file such as `Movies/Alien (1979)/poster.jpg` in that folder.
2. **Add the container.** Copy the [compose example](#compose-example) and change the three folders on the left:
   AURA's save folder → `/aura-staging`, Kometa's config folder (the one with `config.yml`) → `/kometa`, and an empty
   folder of its own → `/data`. Leave the part after each `:` as it is.
   Set `user:` to the owner of your Kometa assets, so the tool may write there. This shows the owner as two numbers, for
   example `1000 1000`, which you write as `"1000:1000"` (use your own folder):
   ```
   ls -ln /srv/kometa/config
   ```
3. **Start it.** Run this in the folder that holds your compose file:
   ```
   docker compose up -d aura-kometa-handoff
   ```
   Then check it:
   ```
   docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --check
   ```
   *You should see:* every line `ok` (or `..` for information). A line marked `FIX` says what to change; change it and
   run `--check` again.
4. **Watch a dry run:**
   ```
   docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run
   ```
   *You should see:* `would copy Movies/Alien (1979)/poster.jpg -> Movies/Alien (1979).jpg` for each image in staging.
   Nothing is changed yet.
5. **Let it run.** You don't have to do anything: it runs by itself every 15 minutes. To see what it did:
   ```
   docker logs aura-kometa-handoff
   ```
   *You should see:* `copied …` for each image. Kometa puts the new images in Plex on its next run, usually the next night
   ([when Kometa runs](https://kometa.wiki/en/latest/kometa/guides/scheduling/)).

That's all most people need. Two things can come up later:
- **A show waits with "special case, waiting for episodes.txt".** Its title cards are numbered differently from your
  Plex library; one line in `episodes.txt` fixes it. See [Special cases](#special-cases-episodestxt), which has
  [worked examples](#worked-examples) for the usual situations.
- **Your own artwork must never be replaced:** add it to [`protected.txt`](#protecting-your-own-artwork).

No Docker? The same script runs with plain Python on Linux, macOS and [Windows](#windows).

## Install

### Docker (recommended)

Stable releases come from the [MediUX team's repository](https://github.com/mediux-team/aura-kometa-handoff).
New versions are built and tested in the [development repository](https://github.com/fa11en82/aura-kometa-handoff)
first and move to MediUX's once they're known good, with the same version number and code.

| | Image |
|---|---|
| **Stable** (recommended) | `ghcr.io/mediux-team/aura-kometa-handoff`, or on Docker Hub `fa11en82/aura-kometa-handoff` (same as `docker.io/fa11en82/aura-kometa-handoff`) |
| Development (being tested) | `ghcr.io/mediux-team/aura-kometa-handoff:develop`, or on Docker Hub `fa11en82/aura-kometa-handoff:develop` |

**Not sure? Use the first one.** The rest of this part is background; skip to the [compose example](#compose-example).

The two stable images are the same image, with the same tags and digest. Every stable version was a development
version first, on the `develop` branch; `main` is the stable version. Since 1.8.6, development builds are named
`X.Y.Z-develop` in the log, `--version` and `--check`, with the image tags `develop` (the newest) and `X.Y.Z-develop`;
stable builds show just `X.Y.Z`.

Docker Hub is the one NAS apps such as Synology Container Manager, Unraid's Apps tab or Portainer search. It limits
anonymous pulls per IP address, which a container that updates daily won't reach. GHCR has no such limit for public
images.

#### Compose example

Add this to your `docker-compose.yml`. If the file already has a `services:` line, leave out the first line here and paste
the rest under your other containers. Keep the spaces at the start of the lines exactly as they are.
```yaml
services:
  aura-kometa-handoff:
    image: ghcr.io/mediux-team/aura-kometa-handoff:latest   # or Docker Hub: fa11en82/aura-kometa-handoff:latest
    container_name: aura-kometa-handoff
    restart: unless-stopped
    user: "1000:1000"                         # the owner of your Kometa asset folder (ls -ln)
    environment:
      - TZ=Etc/UTC                            # your time zone, for the log
      - INTERVAL=15m                          # how often it runs
    volumes:
      - /srv/aura/staging:/aura-staging         # AURA's "Save images locally" folder
      - /srv/kometa/config:/kometa              # Kometa's config folder: config.yml and assets/
      - /srv/aura-kometa-handoff:/data          # its own files (state, protected.txt, replaced/, settings)
```
Use your own folders on the left. With Kometa's usual layout (`config.yml` and `assets/` in its config folder) that's
all the setup it needs; [step 1](#1-set-up-aura-to-save-images) sets up AURA. A fuller example with the optional
settings is in [docker-compose.example.yml](docker-compose.example.yml).
The container is marked unhealthy if no run has finished for two intervals. Images: `linux/amd64` and `linux/arm64`;
tags `latest`, `1.8`, `1.8.0` on both registries.

### Without Docker

| What | Link |
|---|---|
| **Everything in one ZIP** (script, settings example, Windows launcher, this README) | [aura-kometa-handoff.zip](https://github.com/mediux-team/aura-kometa-handoff/releases/latest/download/aura-kometa-handoff.zip) |
| **Just the script** | [aura-kometa-handoff.py](https://github.com/mediux-team/aura-kometa-handoff/raw/main/aura-kometa-handoff.py), right-click → *Save link as* |

Python 3.8 or newer, nothing else to install. For example into Kometa's config folder, to run it inside Kometa's
container (which already has Python). Replace `/path/to/kometa/config` with your own folder:
```
cd /path/to/kometa/config
curl -fsSL -o aura-kometa-handoff.zip https://github.com/mediux-team/aura-kometa-handoff/releases/latest/download/aura-kometa-handoff.zip
unzip aura-kometa-handoff.zip
```
That makes a folder called `aura-handoff`. Then make your own settings file from the example:
```
cp aura-handoff/aura-handoff.ini.example aura-handoff/aura-handoff.ini
```
To update, download it again: your `aura-handoff.ini`, `protected.txt` and state aren't in the ZIP, so they're kept.
Each [release](https://github.com/mediux-team/aura-kometa-handoff/releases) has the ZIP and its changes.

### Windows

The script runs on Windows too (Plex, AURA and Kometa can be anywhere it can reach).
- **Docker Desktop:** use the [Docker setup](#docker-recommended) with Windows folders on the left, e.g.
  `C:/AURA/staging:/aura-staging` and `C:/Kometa/config:/kometa`. Leave out the `user:` line.
- **Without Docker:**
  1. Install Python 3 from [python.org](https://www.python.org/downloads/windows/) (it installs the `py` launcher).
  2. Unzip [aura-kometa-handoff.zip](https://github.com/mediux-team/aura-kometa-handoff/releases/latest/download/aura-kometa-handoff.zip),
     for example to `C:\AURA\aura-handoff`.
  3. Copy `aura-handoff.ini.example` to `aura-handoff.ini` and set your folders, for example:
     ```ini
     [paths]
     staging = C:\AURA\staging
     assets = C:\Kometa\config\assets
     kometa_config = C:\Kometa\config\config.yml
     ```
     If AURA runs in Docker Desktop, `staging` is the Windows folder you mapped to AURA's save path.
  4. Test it. Open the folder in File Explorer, click the address bar, type `cmd` and press Enter: a black window (the
     Command Prompt) opens in that folder. Check the setup:
     ```
     aura-handoff.bat --check
     ```
     Every line should say `ok`. Then see what it would do:
     ```
     aura-handoff.bat --dry-run
     ```
  5. Run it every 15 minutes with Task Scheduler. In a Command Prompt:
     ```
     schtasks /Create /TN "AURA hand-off" /SC MINUTE /MO 15 /TR "\"C:\AURA\aura-handoff\aura-handoff.bat\""
     ```
     `aura-handoff.bat` without arguments runs it once and adds the output to `aura-handoff.log` next to it. To stop
     the window flashing up, open the task in Task Scheduler and choose *Run whether user is logged on or not*.
     Or keep it running in an open window instead:
     ```
     py -3 aura-kometa-handoff.py --loop
     ```

## How and why it was developed

*Background reading. You don't need it to use the tool.*

### The problem

[AURA](https://github.com/mediux-team/aura) makes choosing MediUX artwork easy: browse the sets, click, done. But
AURA applies the images to Plex directly, and my posters are managed by **Kometa** from its asset folders. On its
next run Kometa put my assets back over everything I had picked in AURA, and nothing I picked in AURA ended up in my
assets, which are also my artwork backup.

Without AURA, the usual way to get MediUX artwork into Kometa is to copy each set's **Kometa YAML** from MediUX
into a metadata file, one block per show or movie, and repeat that whenever a set changes, a creator adds title cards
for a new season, or you pick a different set. With dozens or hundreds of sets that's a lot of copying, and the
YAML only covers what it held on the day you copied it. I wanted to choose artwork by clicking in AURA and have
Kometa keep up by itself: no YAML lists to fetch, paste or maintain, and sets with **Auto Download** in AURA bringing
their updates (new title cards, replaced posters) into Kometa's assets on their own.

AURA can save the images to a folder as well. The catch is the file names. Kometa finds an asset by the item's
**folder name** in your media library (`Alien (1979).jpg`), and in my libraries about 1 in 4 folders differ from the
Plex title: a different year, an edition, `{tmdb-…}` tags, punctuation. AURA's name templates couldn't use the
folder name then, but they could use the **TMDb ID**. So AURA saved by ID, and this tool asks Plex which item has that
ID and what its folder is called, and copies the image to the name Kometa looks for. (AURA 1.1.x added
`{{FolderName}}`; both ways work now.)

### How it grew

It started as a script on my own server and grew one real problem at a time. Each version fixed something that
actually happened:

| Version | What happened | What it does about it |
|---|---|---|
| 1.0 | Images picked in AURA never reached Kometa; the alternative was fetching each set's YAML from MediUX by hand and keeping it up to date | Looks each TMDb ID up in Plex and copies the image under Kometa's name. A replaced asset is kept 14 days in `replaced/`, my own artwork can be protected (`protected.txt`), and a problem is posted to Discord once instead of every run |
| 1.0 | `Alien (1979).jpg` and `Alien (1979).png` side by side: Kometa picked one at random | Other formats of the same asset are moved aside, so there is only ever one file per image |
| 1.1 – 1.2 | AURA 1.1.0 started saving **collection** images, in folders named after the collection | Any folder with `collection-*` images is a collection; its name is matched to Kometa's collection asset or Plex collection. Titles that are numbers (`300`) are tried as names before TMDb IDs |
| 1.3 | AURA's save folder kept growing: every image existed twice | Staging files are deleted as soon as they're handed off |
| 1.3 | An item that got a new set kept images from the old set (old background, Season 3 the new set doesn't have) | Optional leftover cleanup from AURA's own database: what the new set doesn't cover goes to `replaced/` |
| 1.4 | AURA started naming folders after a library's **root folder** (`movies-d`) instead of the library | A root folder's name counts as its library |
| 1.4 | The same collection arrived twice (two root folders) and the older one could win | Newest wins |
| 1.4 | Images AURA saved that could never be placed piled up in staging forever | Held 24 hours (`hold_hours`), then moved to `replaced/<date>/Unplaced/`, never just deleted |
| 1.4 | A collection image arrived before Kometa had made the collection (Kometa skips collections below `minimum_items`) | It waits, with no time limit, and goes in once the collection exists |
| 1.4 | AURA **created its own Plex collections** ("The Avengers Collection") next to Kometa's ("The Avengers"), and locked the movies' Collection field | Optional: those collections are ignored and deleted, and the field is unlocked again |
| 1.5 | Running it meant a cron line on the host and `docker exec` into Kometa; it couldn't run on Windows at all | Its own Docker image with a schedule and healthcheck; settings as environment variables; Windows support with a `.bat` launcher |
| 1.6 | Its Discord posts belonged in AURA's channel, not Kometa's | `discord_webhook = aura` reads AURA's own webhook |
| 1.8 | AURA can save a single **standalone image** next to a set (one title card by another creator); the set doesn't have it, so it looked like a leftover | Standalone images saved in AURA are kept |
| 1.8 | A leftover removed from Kometa's folder kept showing in Plex: Kometa had uploaded it, and with the asset gone Kometa does nothing more | Plex's own image (from its agent) is put back for each removed leftover; `--reset-plex` does the same for any image by hand |
| 1.7 | AURA learned `{{FolderName}}` and new image types; title cards landed on the wrong episode when a library numbers episodes differently (Firefly's DVD order, anime in TVDB order), or AURA skipped them altogether; a poster-only set removed the existing background | Folder-name staging and editions; logos, square art and season backdrops; special cases wait for `episodes.txt` instead of being guessed; title cards AURA skips (Plex numbers the show differently) are fetched, and followed for Auto Download sets; leftovers only of image types you took from a set |

### What it's careful about

- **Never loses an image.** Anything it replaces or gives up on is moved to `replaced/` and kept 14 days.
- **Changes only what it's meant to.** It writes to Kometa's asset folders and its own folder. It reads AURA's
  database read-only. In Plex it only puts Plex's own image back for a [leftover it removed](#leftovers-in-plex), and
  deletes collections only if you turn on [`aura_collections = delete`](#collections-aura-creates).
- **Tells you once.** Each problem is posted to Discord one time, not every 15 minutes.
- **Safe to run any time.** It remembers what it handed off, skips files AURA is still writing, and a second run
  that starts while one is busy just exits. `--dry-run` shows everything it would do without doing it.

On my server it has handed several thousand images over to Kometa since December 2026.

## How it works

AURA saves the image in the staging folder. This tool asks Plex what the item's folder is called, and copies the image to
Kometa's folder under that name. Kometa then finds it and puts it in Plex:
```
AURA ── saves by TMDb ID ──▶ <staging>/Movies/348/poster.jpg
                                        │
aura-kometa-handoff.py (every 15 min):  │ asks Plex: TMDb 348 in Movies = folder "Alien (1979)"
                                        ▼
                             <assets>/Movies/Alien (1979).jpg ──▶ Kometa applies it on its next run
```

Kometa can keep all images of a library in one folder (**flat**) or give each item a folder of its own (**folders**). The line
`asset_folders:` in Kometa's `config.yml` says which one you use ([Kometa's page about its settings](https://kometa.wiki/en/latest/config/settings/)). The names
then are:

| AURA saves | Kometa `asset_folders: false` (`layout = flat`) | Kometa `asset_folders: true` (`layout = folders`) |
|---|---|---|
| `poster` | `Alien (1979).jpg` | `Alien (1979)/poster.jpg` |
| `background` | `Alien (1979)_background.jpg` | `Alien (1979)/background.jpg` |
| `Season01` (`Season00` = specials) | `Severance (2022)_Season01.jpg` | `Severance (2022)/Season01.jpg` |
| `S01E02` (title card) | `Severance (2022)_S01E02.jpg` | `Severance (2022)/S01E02.jpg` |

What it takes care of:
- **Replacing safely:** an asset it replaces (same name, any image type: `.jpg`, `.png`, `.webp`…, any case) is moved
  to `replaced/<date>/` and kept 14 days, so a change of mind costs nothing.
- **Protected items:** list items or single images in `protected.txt` and they're never replaced (see
  [below](#protecting-your-own-artwork)).
- **Problems are reported once:** an image whose TMDb ID isn't in that Plex library, with an unexpected name, or in no
  library or collection folder, is posted to Discord once and retried every run for 24 hours (`hold_hours`). If it
  still can't be placed, it's moved out of staging to `replaced/<date>/Unplaced/` and listed once more.
- **Collections that don't exist yet:** a collection image waits in staging, with no time limit, until the collection
  exists (see [below](#waiting-for-a-collection)).
- **Newest wins:** if AURA saved the same image twice (for example a collection under two library folders), the one
  it saved last is used and the older one is skipped.
- **Staging tidies itself:** an image is deleted from staging as soon as it's handed off (since 1.3.0; set
  `staging_days` to keep them longer). Protected and unmatched images stay until they can be applied. It can leave a
  tiny [placeholder](#placeholders-no-repeat-downloads) behind so AURA doesn't download the same image again.
- **Leftovers from an older set (optional):** when an item gets a new set, its older images that the new set doesn't
  cover are moved to `replaced/` too, and Plex's own image is put back so Plex stops showing them (see
  [Leftovers](#leftovers-from-an-older-set)). Needs `[paths] aura_db`.
- **The same movie twice** (two editions in two folders): both folders get the image.
- **Unfinished files:** an image younger than 60 seconds is left for the next run, in case AURA is still writing it.
- `--dry-run` shows what it would do and changes nothing; `--check` tests your setup.

It only writes into your asset folders and its own folder. It doesn't change AURA. In Plex it changes only two things:
for a [leftover it removed](#leftovers-in-plex) it puts Plex's own image back (`leftovers_in_plex`), and with
[`aura_collections = delete`](#collections-aura-creates) it deletes the Plex collections AURA creates itself.

## What you need

- [AURA](https://mediux-team.github.io/aura/installation/) and [Kometa](https://kometa.wiki/en/latest/kometa/install/), both working, with Kometa using
  [assets](https://kometa.wiki/en/latest/kometa/guides/assets/): its `config.yml` has a line `asset_directory`.
- Plex. The script reads the Plex address and token from Kometa's `config.yml` (or you can set them).
- Docker, or Python 3.8 or newer (Kometa's container already has it). It runs anywhere that can see AURA's staging
  folder and Kometa's asset folder and reach Plex.

## Setup

### 1. Set up AURA to save images

Open AURA in your browser and go to its settings ([AURA's page about them](https://mediux-team.github.io/aura/config/)). Turn on **saving images locally**, set the path to a folder of its own (here `/aura-staging`
inside the AURA container), and set the name templates. A name template tells AURA what to call each file. **Copy the middle
column of this table**, one box after the other. AURA fills in the parts between `{{ }}` itself. Since AURA 1.1.x, AURA can name the folder after the
movie's or show's **folder on disk** (`{{FolderName}}`), the name Kometa uses; that's the recommended setup:

| Image | Name template (recommended, AURA 1.1.x) | Or by TMDb ID (any AURA version) |
|---|---|---|
| Poster | `/{{LibraryTitle}}/{{FolderName}}/poster` | `/{{LibraryTitle}}/{{TMDBID}}/poster` |
| Backdrop | `/{{LibraryTitle}}/{{FolderName}}/background` | `/{{LibraryTitle}}/{{TMDBID}}/background` |
| Season poster | `/{{LibraryTitle}}/{{FolderName}}/Season{{SeasonNumber}}` | `/{{LibraryTitle}}/{{TMDBID}}/Season{{SeasonNumber}}` |
| Special season poster | `/{{LibraryTitle}}/{{FolderName}}/Season00` | `/{{LibraryTitle}}/{{TMDBID}}/Season00` |
| Title card | `/{{LibraryTitle}}/{{FolderName}}/S{{SeasonNumber}}E{{EpisodeNumber}}` | `/{{LibraryTitle}}/{{TMDBID}}/S{{SeasonNumber}}E{{EpisodeNumber}}` |
| Logo | `/{{LibraryTitle}}/{{FolderName}}/logo` | `/{{LibraryTitle}}/{{TMDBID}}/logo` |
| Square art | `/{{LibraryTitle}}/{{FolderName}}/square` | `/{{LibraryTitle}}/{{TMDBID}}/square` |
| Season backdrop | `/{{LibraryTitle}}/{{FolderName}}/Season{{SeasonNumber}}_background` | `/{{LibraryTitle}}/{{TMDBID}}/Season{{SeasonNumber}}_background` |
| Special season backdrop | `/{{LibraryTitle}}/{{FolderName}}/Season00_background` | `/{{LibraryTitle}}/{{TMDBID}}/Season00_background` |
| Collection poster | `/{{LibraryTitle}}/{{Title}}/collection-poster` | |
| Collection backdrop | `/{{LibraryTitle}}/{{Title}}/collection-backdrop` | |
| Collection logo | `/{{LibraryTitle}}/{{Title}}/collection-logo` | |
| Collection square art | `/{{LibraryTitle}}/{{Title}}/collection-square` | |

- **By folder name** the staging folders mirror Kometa's own names, and each edition of a movie (its own folder) gets
  its own images. **By TMDb ID** the script asks Plex which item has that ID; every folder with that ID gets the image.
  For editions by ID: `/{{LibraryTitle}}/{{TMDBID}}-{{Edition}}/poster` (the item without an edition gets `<ID>-`).
  Both kinds can be in staging at the same time, so switching templates needs nothing else.
- AURA's own default names work too: `season1-backdrop` and `season-specials-backdrop` are read as `Season01_background`
  and `Season00_background`. A template without a leading `/` still saves into staging (under the library's root folder
  name and the item's folder). `--check` reads AURA's templates and flags any whose file names the hand-off can't place.
- Logos, square art and season backdrops are new image types in AURA 1.1.2; Kometa uses them as `logo`, `square` and
  `Season01_background`. AURA's **thumb** has no Kometa asset, so it's left alone; don't select it, or leave its name.
- Collections: use `{{LibraryTitle}}` (the library's name), not AURA's default `{{LibraryFolderName}}` (a folder on
  disk). Both work, but with the library's name collections sort into the right library.

If you set AURA up with a `config.yaml`, the same in its format (AURA reads this file on its first start; after that,
change settings in the web UI):
```yaml
Images:
  SaveImagesLocally:
    Enabled: true
    Path: "/aura-staging"
    NameTemplates:
      Poster: "/{{LibraryTitle}}/{{FolderName}}/poster"
      Backdrop: "/{{LibraryTitle}}/{{FolderName}}/background"
      SeasonPoster: "/{{LibraryTitle}}/{{FolderName}}/Season{{SeasonNumber}}"
      SpecialSeasonPoster: "/{{LibraryTitle}}/{{FolderName}}/Season00"
      Titlecard: "/{{LibraryTitle}}/{{FolderName}}/S{{SeasonNumber}}E{{EpisodeNumber}}"
      Logo: "/{{LibraryTitle}}/{{FolderName}}/logo"
      SquareArt: "/{{LibraryTitle}}/{{FolderName}}/square"
      SeasonBackdrop: "/{{LibraryTitle}}/{{FolderName}}/Season{{SeasonNumber}}_background"
      SpecialSeasonBackdrop: "/{{LibraryTitle}}/{{FolderName}}/Season00_background"
      CollectionPoster: "/{{LibraryTitle}}/{{Title}}/collection-poster"
      CollectionBackdrop: "/{{LibraryTitle}}/{{Title}}/collection-backdrop"
      CollectionLogo: "/{{LibraryTitle}}/{{Title}}/collection-logo"
      CollectionSquareArt: "/{{LibraryTitle}}/{{Title}}/collection-square"
```
`{{LibraryTitle}}` is the Plex library's name, which is how the script knows which library to look in. A top folder
named after one of the library's **root folders** works too (AURA's `{{LibraryFolderName}}`, e.g. `movies-4k` for
`/data/movies-4k` in "4K Movies"), so a library with several root folders can be saved under any of them.

### 2. The folders

AURA's staging folder needs to be a folder on your server that AURA can write to and the hand-off can see:
```yaml
  aura:
    image: ghcr.io/mediux-team/aura:latest
    volumes:
      - /srv/aura/config:/config
      - /srv/aura/staging:/aura-staging          # AURA saves here
```
**Docker:** mount that folder at `/aura-staging` and Kometa's config folder at `/kometa` (see [Install](#docker-recommended)).
The hand-off reads `/kometa/config.yml` (Plex url/token, Discord webhook) and writes to `/kometa/assets`.

**Inside Kometa's container** (the ZIP): add the staging folder to Kometa's volumes with the same path, then recreate
Kometa with the command below the example:
```yaml
  kometa:
    image: kometateam/kometa
    volumes:
      - /srv/kometa/config:/config               # config.yml, assets/, and aura-handoff/ from the ZIP
      - /srv/aura/staging:/aura-staging          # add this: the same folder, same path
```
```
docker compose up -d kometa
```

### 3. Settings

**You can skip this part at first.** Every setting is optional; with Kometa's usual layout, the defaults already fit. When you
want to change one, set it in either place:
- **`aura-handoff.ini`**: copy `aura-handoff.ini.example`. Docker: put it in `/data`; ZIP: next to the script.
- **Environment variables**, which win over the file: `HANDOFF_` + the setting's name in capitals
  (`HANDOFF_AURA_DB`, `HANDOFF_HOLD_HOURS`, `HANDOFF_LAYOUT`…), `HANDOFF_PLEX_URL` / `HANDOFF_PLEX_TOKEN` for `[plex]`,
  and `HANDOFF_LIBRARIES=Movies=Movies; 4K Movies=Movies` for `[libraries]`. Settings are read again on every run.

In the Docker image the path defaults are `/aura-staging`, `/kometa/assets`, `/kometa/config.yml` and `/data`; the
table shows the ZIP's defaults:

| Setting | Default | Meaning |
|---|---|---|
| `[paths] staging` | `/aura-staging` | AURA's save folder |
| `[paths] assets` | `/config/assets` | Kometa's asset folder |
| `[paths] kometa_config` | `/config/config.yml` | Plex url/token and a Discord webhook are read from it |
| `[paths] data` | the script's folder | where `state.json`, `protected.txt` and `replaced/` live |
| `[plex] url`, `token` | from Kometa's config | only if you want other values. `<<PLEX_TOKEN>>`-style Kometa variables are read from the environment |
| `[options] layout` | `flat` | `flat` for `asset_folders: false`, `folders` for `asset_folders: true` |
| `[options] keep_replaced_days` | `14` | how long replaced assets are kept |
| `[paths] aura_db` | empty (off) | AURA's `AURA.db`, read-only, to remove [leftovers](#leftovers-from-an-older-set) |
| `[options] staging_days` | `0` | days an image stays in staging after the hand-off (`0` = deleted in the same run, `never` = kept) |
| `[options] placeholders` | `off` | `on` = leave a tiny file in staging for each image handed off, so AURA doesn't download it again when only your video file changed; see [Placeholders](#placeholders-no-repeat-downloads) |
| `[options] discord_webhook` | `kometa` | `kometa` = the first Discord webhook in Kometa's `run_end`, `error` or `changes`; `aura` = the webhook of AURA's own Discord notification (AURA Settings → Notifications), read from `aura_db` on every run, Kometa's if AURA has none; or a webhook URL; or `none` |
| `[options] hold_hours` | `24` | hours an image that can't be placed stays in staging before it's moved to `replaced/<date>/Unplaced/`; `never` = keep retrying. Collection images waiting for their collection have no limit |
| `[options] leftovers_in_plex` | `reset` | `reset` = when a [leftover](#leftovers-from-an-older-set) is removed, put Plex's own image back so Plex stops showing it (see [Leftovers in Plex](#leftovers-in-plex)); `keep` = leave Plex as it is |
| `[options] aura_collections` | `keep` | `delete` = delete the Plex collections AURA creates itself, so only Kometa's count. Needs `aura_db`; see [Collections AURA creates](#collections-aura-creates) |
| `[options] episode_matching` | `on` | checks where each season/episode image belongs and holds [special cases](#special-cases-episodestxt); `off` = copy by number like before 1.7.0. Needs a TMDb API key |
| `[options] fetch_skipped` | `on` | fetches the title cards and season images AURA [skips](#images-aura-skips) because Plex has no episode with that number, so they can be placed by TMDb; rechecked for Auto Download sets when Plex adds episodes. Needs `aura_db`, episode matching and a TMDb key |
| `[tmdb] apikey` | Kometa's | TMDb API key for episode matching (and numeric collection names); read from Kometa's `tmdb: apikey` when not set |
| `[options] collections` | `Collections` | folder under assets for collection images (must be in Kometa's `asset_directory`); `.` = the assets folder. needs AURA 1.1.0 or later, see [Collections](#collections-new-in-aura-110) |
| `[libraries]` | empty | empty = every library AURA saves, into the asset subfolder of the same name. Otherwise `<Plex library> = <folder under assets>` per library: only those are handed off. An empty value is the assets folder itself |

Examples for `[libraries]`:
```ini
[libraries]
# all libraries share one asset folder
Movies =
TV Shows =

# or: Plex library "4K Movies" uses the assets/Movies folder
4K Movies = Movies
```

Your Kometa config must look in the same folders ([how `asset_directory` works](https://kometa.wiki/en/latest/kometa/guides/assets/)), for example:
```yaml
libraries:
  Movies:
    settings:
      asset_directory: config/assets/Movies
```

### 4. Test it

Check the setup:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --check
```
See what it would do, without doing it:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run
```
If you use the ZIP inside Kometa's container, check it like this instead:
```
docker exec kometa python3 /config/aura-handoff/aura-kometa-handoff.py --check
```
`--check` shows each folder, whether Plex answers, which libraries are in staging and where they'll go. Lines marked
`FIX` say what to change. `--dry-run` lists every copy it would make. Then save one poster in AURA, run the script
without `--dry-run`, and look for the file in your assets.

### 5. How often it runs

**Docker:** every `INTERVAL` (default `15m`; `90s`, `1h`… work too, at least 1 minute), starting when the container
starts. To try something without waiting, run it once now:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py
```
That's safe while the container is running: a run that starts while another is busy just exits. To start it in dry-run mode, set the command to `--loop --dry-run`.

**ZIP:** use cron, the scheduler built into Linux. Open your schedule:
```
crontab -e
```
Paste this line at the end of the file that opens (with your own folders), then save and close it:
```
*/15 * * * * docker exec -u 1000:1000 kometa python3 /config/aura-handoff/aura-kometa-handoff.py >> /srv/kometa/config/aura-handoff/aura-handoff.log 2>&1
```
`-u 1000:1000` makes the new files belong to your user (use the owner of your asset folder: `ls -ln`). Without it,
the files are owned by the container's user, often root. Or run it with Python directly, with the paths in
`aura-handoff.ini` set to your host folders:
```
*/15 * * * * python3 /srv/aura-handoff/aura-kometa-handoff.py >> /srv/aura-handoff/aura-handoff.log 2>&1
```
Or keep it running (it uses `INTERVAL` from the environment):
```
python3 aura-kometa-handoff.py --loop
```
Kometa picks the images up on its next run.

## Commands

### Options

| Option | What it does |
|---|---|
| *(none)* | one run, then exit. In the Docker image the default command is `--loop` instead |
| `--check` | tests the settings, folders, Plex, AURA's database and Discord; changes nothing. Lines marked `FIX` say what to change |
| `--dry-run` | a full run that only logs what it would do: no copies, no deletions, no Discord posts, nothing saved |
| `--once` | one run, then exit (useful as the Docker command, which otherwise loops) |
| `--loop` | keeps running: one run every `INTERVAL` (default 15 minutes). `--loop --dry-run` keeps dry-running |
| `--fix-episodes` | re-sorts season/episode images already in Kometa's folders the way `episodes.txt` says, and lists special cases that have no line yet. With `--dry-run` it only lists the moves. Needs `aura_db` and a TMDb key |
| `--reset-plex IMAGE…` | puts Plex's own image back for these images, named as in `protected.txt` (`"TV Shows/Severance (2022)_Season01"`). Refuses an image whose asset is still in Kometa's folder. With `--dry-run` it only shows what it would pick. See [Leftovers in Plex](#leftovers-in-plex) |
| `--health` | exit code 0 if a run finished within 2 × `INTERVAL` + 5 minutes, else 1 (the Docker healthcheck) |
| `--config FILE` | settings file (default: `HANDOFF_CONFIG`, else `aura-handoff.ini` next to the script) |
| `--version` | prints the version |
| `--help` | lists the options |

### One-off use

**Docker, container running** (`docker exec` uses the container's own settings and user):

Test the setup:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --check
```

What it would do now:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run
```

Run now, don't wait for the schedule:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py
```

When the last run finished:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --health
```

Show the version:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --version
```

Cards on the wrong episode:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --fix-episodes --dry-run
```

Plex still shows a removed image:
```
docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --reset-plex "TV Shows/Severance (2022)_Season03"
```

What it has done:
```
docker logs aura-kometa-handoff --tail 50
```

Follow it live:
```
docker logs -f aura-kometa-handoff
```

**Docker, without a running container** (same volumes as in the compose file; `--once` so it exits):

Test the setup:
```
docker run --rm -u 1000:1000 -v /srv/aura/staging:/aura-staging -v /srv/kometa/config:/kometa \
  -v /srv/aura-kometa-handoff:/data ghcr.io/mediux-team/aura-kometa-handoff --check
```

One run:
```
docker run --rm -u 1000:1000 -v /srv/aura/staging:/aura-staging -v /srv/kometa/config:/kometa \
  -v /srv/aura-kometa-handoff:/data ghcr.io/mediux-team/aura-kometa-handoff --once
```

**Python on Linux or macOS** (from the folder with the script, or give its full path):

Test the setup:
```
python3 aura-kometa-handoff.py --check
```

What it would do now:
```
python3 aura-kometa-handoff.py --dry-run
```

One run:
```
python3 aura-kometa-handoff.py
```

Use another settings file:
```
python3 aura-kometa-handoff.py --config /srv/aura-handoff/other.ini --dry-run
```

Try a setting without editing the ini:
```
HANDOFF_HOLD_HOURS=never python3 aura-kometa-handoff.py --dry-run
```

**Inside Kometa's container** (the ZIP unpacked into Kometa's config folder):

Test the setup:
```
docker exec kometa python3 /config/aura-handoff/aura-kometa-handoff.py --check
```

One run:
```
docker exec -u 1000:1000 kometa python3 /config/aura-handoff/aura-kometa-handoff.py
```

**Windows** (Command Prompt in the unzipped folder):

Test the setup:
```
aura-handoff.bat --check
```

What it would do now:
```
aura-handoff.bat --dry-run
```

One run (its messages are added to `aura-handoff.log`):
```
aura-handoff.bat
```

Read what it has done:
```
type aura-handoff.log
```

### Scheduled use

**Docker** schedules itself: one run when the container starts, then every `INTERVAL`.
```yaml
    environment:
      - INTERVAL=15m           # 90s, 15m, 1h… (at least 1 minute)
    # command: ["--loop", "--dry-run"]    # try it out first: dry runs on the schedule
```

Start (or apply compose changes):
```
docker compose up -d aura-kometa-handoff
```

Restart (settings in the ini apply without this):
```
docker compose restart aura-kometa-handoff
```

Pause the schedule:
```
docker compose stop aura-kometa-handoff
```

Update:
```
docker compose pull aura-kometa-handoff && docker compose up -d aura-kometa-handoff
```

Healthy / unhealthy:
```
docker inspect --format '{{.State.Health.Status}}' aura-kometa-handoff
```
Watchtower or similar can keep it updated: `latest` follows every release, `1.8` only bug fixes of 1.8.

**cron on Linux or macOS.** Open your schedule, and paste **one** of the two lines below at the end of the file:
```
crontab -e
```
With Python on the host:
```
*/15 * * * * python3 /srv/aura-handoff/aura-kometa-handoff.py >> /srv/aura-handoff/aura-handoff.log 2>&1
```
Or inside Kometa's container (`-u` is the owner of your asset folder):
```
*/15 * * * * docker exec -u 1000:1000 kometa python3 /config/aura-handoff/aura-kometa-handoff.py >> /srv/kometa/config/aura-handoff/aura-handoff.log 2>&1
```
Remove the line again with `crontab -e` to stop it.

**systemd** (Linux, instead of cron; for people who know it). As your user, make the file
`~/.config/systemd/user/aura-handoff.service` with this in it:
```ini
[Unit]
Description=AURA -> Kometa hand-off

[Service]
ExecStart=/usr/bin/python3 /srv/aura-handoff/aura-kometa-handoff.py --loop
Environment=INTERVAL=15m
Restart=on-failure

[Install]
WantedBy=default.target
```

Make systemd read the new file:
```
systemctl --user daemon-reload
```

Start now and at every boot (loginctl enable-linger $USER: also when logged out):
```
systemctl --user enable --now aura-handoff
```

Its log:
```
journalctl --user -u aura-handoff -f
```

Stop it:
```
systemctl --user disable --now aura-handoff
```

**Windows Task Scheduler** (Command Prompt):

Make the task (it runs every 15 minutes):
```
schtasks /Create /TN "AURA hand-off" /SC MINUTE /MO 15 /TR "\"C:\AURA\aura-handoff\aura-handoff.bat\""
```

Run it now:
```
schtasks /Run /TN "AURA hand-off"
```

Last and next run:
```
schtasks /Query /TN "AURA hand-off" /V /FO LIST
```

Pause (/ENABLE to resume):
```
schtasks /Change /TN "AURA hand-off" /DISABLE
```

Remove it:
```
schtasks /Delete /TN "AURA hand-off" /F
```
To stop a window flashing up every 15 minutes, open the task in Task Scheduler and choose *Run whether user is
logged on or not*.

**Any system, kept running in a window.** Ctrl+C stops it. On Windows, type `py -3` instead of `python3`:
```
python3 aura-kometa-handoff.py --loop
```

### Environment variables

Every setting can be an environment variable; it wins over `aura-handoff.ini`. Empty = not set.

| Variable | Setting | Docker default |
|---|---|---|
| `INTERVAL` or `HANDOFF_INTERVAL` | time between runs with `--loop` | `15` (minutes) |
| `HANDOFF_CONFIG` | path of the settings file | `/data/aura-handoff.ini` |
| `HANDOFF_STAGING` | `[paths] staging` | `/aura-staging` |
| `HANDOFF_ASSETS` | `[paths] assets` | `/kometa/assets` |
| `HANDOFF_KOMETA_CONFIG` | `[paths] kometa_config` | `/kometa/config.yml` |
| `HANDOFF_DATA` | `[paths] data` | `/data` |
| `HANDOFF_AURA_DB` | `[paths] aura_db` | *(off)* |
| `HANDOFF_PLEX_URL`, `HANDOFF_PLEX_TOKEN` | `[plex] url`, `token` | from Kometa's config |
| `HANDOFF_LAYOUT` | `[options] layout` | `flat` |
| `HANDOFF_KEEP_REPLACED_DAYS` | `[options] keep_replaced_days` | `14` |
| `HANDOFF_STAGING_DAYS` | `[options] staging_days` | `0` |
| `HANDOFF_PLACEHOLDERS` | `[options] placeholders` | `off` |
| `HANDOFF_HOLD_HOURS` | `[options] hold_hours` | `24` |
| `HANDOFF_DISCORD_WEBHOOK` | `[options] discord_webhook` | `kometa` |
| `HANDOFF_COLLECTIONS` | `[options] collections` | `Collections` |
| `HANDOFF_LEFTOVERS_IN_PLEX` | `[options] leftovers_in_plex` | `reset` |
| `HANDOFF_AURA_COLLECTIONS` | `[options] aura_collections` | `keep` |
| `HANDOFF_EPISODE_MATCHING` | `[options] episode_matching` | `on` |
| `HANDOFF_FETCH_SKIPPED` | `[options] fetch_skipped` | `on` |
| `HANDOFF_TMDB_APIKEY` | `[tmdb] apikey` | from Kometa's config |
| `HANDOFF_LIBRARIES` | `[libraries]`, as `Movies=Movies; 4K Movies=Movies` | *(every library)* |
| `TZ` | time zone of the log | `UTC` |

### Everyday tasks

| To… | Do this |
|---|---|
| use AURA's image after all, for a protected item | remove its line from `protected.txt`; it's applied on the next run if it's still in staging |
| use one image from another set (a wrong title card in yours) | [Images from more than one set](#one-image-from-another-set) |
| keep your own poster | add `<Library>/<folder name>` (or `Collections/<name>`) to `protected.txt` |
| undo a replacement | copy the file from `replaced/<date>/<library>/` back under its original name (without ` [date time]`) |
| get an image back that was moved out | it's in `replaced/<date>/Unplaced/`, named after its staging path |
| drop an image that's waiting for its collection | delete it from AURA's staging folder |
| check everything again from scratch | stop it, delete `state.json`, start it (identical files aren't copied twice; reported problems are posted again) |
| Plex still shows an image that's no longer in Kometa's folder | `--reset-plex "<Library>/<folder name>_<image>"`, see [Leftovers in Plex](#leftovers-in-plex) |
| see what it did | `docker logs aura-kometa-handoff`, `aura-handoff.log`, or the Discord channel |

## Special cases: episodes.txt

**When do you need this?** Only when the log or Discord says `special case, waiting for episodes.txt`. Then the numbers of a show's
title cards don't match the numbers in your Plex, and you choose which numbers are right. You write that choice as one line in a
text file called `episodes.txt`. If the file doesn't exist yet, make it.

MediUX sets are numbered like TMDb. Your library may number episodes differently: TVDB order (most anime), DVD
order, or specials that are really regular episodes. Copied by number, a title card then lands on the wrong episode.
Since 1.7.0 the hand-off checks every show whose season or episode images it hands off:

- It looks each TMDb episode up in Plex: by its TMDb episode ID (Plex's own agent stores them), else by an air date
  only one episode has, else by air date and title (anime libraries with the TVDB agent).
- When every image belongs where its number says (almost every show), it's copied as before.
- When they don't agree, or the set's title names an order ("DVD Order", "Absolute", "TVDB"…), the show is a
  **special case**: its season and episode images wait in staging, with no time limit, and one Discord post (and the
  log) shows both layouts with Plex's episode titles. You decide with one line in **`episodes.txt`** in the data
  folder (`/data/episodes.txt` in Docker, so the `/data` folder on your host), read on every run.

Nothing is lost while a show waits: its images stay in staging until you add a line, and the rest of the run goes on.

### What the message looks like

```
special case, waiting for episodes.txt: Anime/Ghost Stories (2000) (14 image(s) belong to a different Plex episode or season than their number says)
  Anime/Ghost Stories (2000): by number S00E03 (not in Plex)  |  by TMDb episode S00E01 “The Headless Horsemen! Curse of Death”
  Anime/Ghost Stories (2000): by number S01E03 “The Curtain is Raised! The Cursed School Arts Festival: Kutabe”  |  by TMDb episode S01E04 “Requiem from the Dead: Elise”
  Anime/Ghost Stories (2000): by number S01E04 “Requiem from the Dead: Elise”  |  by TMDb episode S01E05 “The Bloody School Sports Festival: Datto”
```
Each line is one image: on the left the Plex episode it would go to **by number** (with Plex's title, or
`not in Plex`), on the right the Plex episode it belongs to **by TMDb** (with its title). Only images where the two
differ are listed. Here the cards' own titles on MediUX match the left side for the regular episodes and the right
side for the special, which gives the line in the [Ghost Stories example](#worked-examples).

### Deciding what to write, step by step

1. **Read the titles.** Open the set on MediUX (or in AURA) and compare the cards' episode titles with the two sides.
   Right side matches → `tmdb`. Left side matches → `number`. A mix → `number` (or `tmdb`) plus a mapping for the
   odd ones out.
2. **Check with your files** when you're not sure: list the show's episodes in Plex or on disk and compare a few
   titles with the set's cards on MediUX.
3. **Write the line** in `episodes.txt`:
   ```
   Anime/Ghost Stories (2000): number; S00E03 = S00E01
   ```
   The part before `:` is the Plex library name and the show's folder name, exactly as the message shows them.
4. **Dry-run it** and read where every card would go:
   ```
   docker exec aura-kometa-handoff python3 /app/aura-kometa-handoff.py --dry-run
   ```
   You'll see `Anime/Ghost Stories (2000): S00E03 -> S00E01 (episodes.txt)` for each card that goes somewhere other
   than its number, and `would copy … -> …` for each file. `tmdb` matches by air date and title, which can go wrong
   (see [Ghost Stories](#tmdb-guesses-wrong-ghost-stories) below), so look at the moves before
   going on.
5. **Let it run**, or run it now without `--dry-run`. The waiting images go in; anything they replace goes to
   `replaced/` for 14 days.

To change your mind later, edit the line; images already placed are moved with `--fix-episodes`
(see [below](#cards-already-placed)).

### The line, part by part

```
# <Library>/<folder name> [set <MediUX set ID>]: <how>; <cards> = <cards>; …
TV Shows/Firefly (2002): number; S00E01-S00E03 = S01E12-S01E14
Anime/Bleach (2004): tmdb
TV Shows/Lois & Clark (1993) [set 12345]: number
TV Shows/Some Show (2010): tmdb; Season00 = skip
```

| Part | Means |
|---|---|
| `number` | copy as numbered (the default when only mappings are given) |
| `tmdb` | each image goes to the Plex episode it belongs to by TMDb; a season poster to the first Plex season holding that TMDb season's episodes. A title card for a TMDb episode the library doesn't have (yet) isn't used (1.8.1; before, it went by its number, onto whatever episode Plex has there) |
| `skip` | don't use the show's season/episode images at all |
| `S00E01-S00E03 = S01E12-S01E14` | these images go there instead (same count on both sides; a range stays in one season; `S00E01-03` is short for the same) |
| `Season01 = Season02` | a season poster (and its backdrop) goes to another season |
| `S00E05 = skip` | don't use this image |
| `[set 12345]` | the line only counts for that MediUX set (the number in the Discord post); another set for the show is asked about again |
| `# …` | a comment: anything after `#` is ignored, so note why you chose it |

Mappings are always the **set's** numbers on the left and **your Plex** numbers on the right. They are applied on
top of `number` or `tmdb`: the listed images go where the mapping says, the rest by the line's `<how>`.

### Worked examples

These are real cases, each with the line that fixed it. Most special cases are one of these patterns.

**TMDb has one long season, Plex splits it in two** (common for anime with the TVDB agent). DAN DA DAN on TMDb is
one season of 24 episodes; Plex has Season 1 (12) and Season 2 (12). AURA only saves cards 1–12 (Plex has no
S01E13), and the hand-off [fetches the rest](#images-aura-skips). By TMDb, card 13 is Plex's S02E01:
```
Anime/DAN DA DAN (2024): tmdb
Anime/You and I Are Polar Opposites (2026): tmdb     # TMDb 1×25 = Plex 12 + 13
```

**TMDb splits a show in two seasons, Plex has one long season.** Turn A Gundam: TMDb 2 × 25, Plex 1 × 50. The set's
Season01 poster fits Plex's Season 1. Its Season02 poster is copied as `Season02` too, which Kometa never uses since
Plex has no Season 2 (add `Season02 = skip` if you'd rather not have the file at all):
```
Anime/Turn A Gundam (1999): number
```

**The set has one season poster, Plex has two seasons.** Mobile Suit Gundam: Iron-Blooded Orphans is one 50-episode
season on TMDb and two in Plex. By TMDb its Season01 poster would belong to both; `number` puts it on Season 1 and
leaves Season 2's poster as it is:
```
Anime/Mobile Suit Gundam Iron-Blooded Orphans (2015): number
```

**A special that your library files as a regular episode.** Make Some Noise's "Cut For Time (Season 1)" is TMDb's
S00E01, but this library files it as S01E11 and has no Specials folder:
```
TV Shows/Make Some Noise (2022): number; S00E01 = S01E11
```

**A special with a different number in Plex.** Ghost Stories: the set's S00E03 "The Headless Horsemen" is Plex's
S00E01; every regular episode matches by number:
```
Anime/Ghost Stories (2000): number; S00E03 = S00E01
```

<a id="tmdb-guesses-wrong-ghost-stories"></a>**`tmdb` guesses wrong.** For that same Ghost Stories library, `tmdb`
shifted the regular cards (card 3 → S01E04, card 4 → S01E05, as in the message above): matching by air date and
title went wrong for this library. The titles showed that the episodes are the same in the same order, so `number` plus the one
special is the right line. **Always dry-run a `tmdb` line and check a few titles** before you let it run.

**A special you don't have, matched to one you do.** Dragon Ball Z: the regular seasons match, and four specials are
numbered differently in Plex, so `tmdb` places them. But TMDb's S00E07 (the Year-End Show) isn't in the library,
and `tmdb` matched it to a different special (Gather Together). Skip that one card:
```
Anime/Dragon Ball Z (1989): tmdb; S00E07 = skip
```

**DVD order.** Firefly's "DVD Order" set puts the DVD-order cards on TMDb's slots: its S01E01 is the pilot, and its
three specials are DVD episodes 12–14. Neither `number` nor `tmdb` alone is right:
```
TV Shows/Firefly (2002): number; S00E01-S00E03 = S01E12-S01E14
```

**Long shows: skip the few cards `tmdb` can't tell apart.** One Piece (a TMDb-order set, a TVDB-ordered library):
`tmdb` places the cards correctly by air date and title, except four: two
TMDb specials that share their air date with regular episodes, and two regular episodes that landed on specials.
Those four are skipped, and the line only counts for that set (its ID is in the message):
```
Anime/One Piece (1999) [set 31718]: tmdb; S00E09 = skip; S00E34 = skip; S15E590 = skip; S18E803 = skip
```

**Good to know about `tmdb`:** a card whose TMDb episode it can't find in Plex keeps its own number. If Plex has a
*different* episode under that number, the card lands there, so look for those in the dry run and `skip` them.

**Why it can't simply be automatic:** a set's numbering is whatever its creator chose, and TMDb's air dates and
titles don't always match your files. The examples above needed `number`, `tmdb`, mappings and skips, and only the
episode titles could tell which.

<a id="cards-already-placed"></a>**Cards already placed by an older version:** `--fix-episodes --dry-run` lists every
special case among the shows you saved in AURA and, for shows with a line, the moves it would make; run it without
`--dry-run` to move them. Only images at least as new as AURA's download of that set are moved (older ones are your
own); anything they replace goes to `replaced/`.

### Images AURA skips

AURA saves a title card only when Plex has an episode with exactly that number (season images likewise). When Plex
splits one TMDb season in two (common for anime), the cards of the second part are never saved, and AURA doesn't say
so. With `fetch_skipped = on` (the default) the hand-off reads the saved set from AURA's database and fetches those
images from MediUX's public image host (`img.mediux.io`, the same files AURA downloads, in AURA's Download Quality)
into staging under their TMDb numbers. From there they go the usual way: a special case until `episodes.txt` says
how, then placed. Only images whose episode Plex has under some number are fetched.

A set is checked each time AURA downloads it. When a set with **Auto Download** on in AURA had skipped images, it's
checked again on every run: when Plex gets new episodes, their cards follow (TMDb's episode list is refreshed first).
Each image is fetched once, again only if MediUX updates it.

## Collections (new in AURA 1.1.0)

> **Status:** AURA saves collection images from **version 1.1.0** (released December 2026). Older versions apply them to
> the Plex collection only, so with those this part has nothing to do. The feature is new on AURA's side, so its
> folder layout may still change; if it does, a new version of this script will follow.

AURA 1.1.0's default: `<save path>/{{LibraryFolderName}}/{{Title}}/collection-poster.<ext>`, `collection-backdrop.<ext>`
and `collection-square.<ext>`. `{{LibraryFolderName}}` is a folder name on disk (for example `movies`), **not** the
Plex library name, so the script doesn't rely on it: **any folder in staging that holds `collection-*` images is read
as a collection, named after that folder.** `collection-square` is skipped quietly (Kometa doesn't use square art) and
cleaned up with the rest of staging. Also accepted:

| In AURA's staging folder | Read as |
|---|---|
| `<anything>/<Collection Name>/collection-poster.jpg`, `collection-backdrop.jpg` | AURA 1.1.0's default |
| `<Library>/<TMDb collection ID>/collection-...` | an ID instead of the name: the folder name is always tried as a name first (titles can be digits, like `300`); only if nothing matches is TMDb asked for that collection ID's name, with Kometa's `tmdb` apikey |
| `Collections/<name>/poster.jpg`, `background.jpg` or `backdrop.jpg` | a `Collections` folder |

Where they go: one shared folder for all libraries, set by `collections` in `[options]` (default `Collections`, under the assets folder), with no library in the name.
**Kometa only finds collection assets in a folder that is in its `asset_directory` list**, for example:
```yaml
settings:
  asset_directory:
  - /config/assets/Movies
  - /config/assets/Collections
```
Kometa finds collection assets by the collection's name, so the script picks the name like this:
1. an asset that's already in the collections folder with a matching name, ignoring case and punctuation
   (`Spider-Man: Spider-Verse` from AURA → your existing `Spider-Man Spider-Verse.jpg`; a trailing " Collection"
   may be dropped);
2. otherwise a Plex collection with that title, from the library the staging folder belongs to first, then any
   other (also ones not listed in `[libraries]`: collection assets are shared by all libraries), named the way Kometa
   names files (`\ / : * ? " < > |` removed, the spaces around them kept: `Alien / Predator` → `Alien  Predator`,
   with two spaces, and so in `protected.txt` too). The log marks these as a "new collection asset name": check it is the
   collection's name in Kometa;
3. otherwise it [waits](#waiting-for-a-collection) until such a collection exists.

flat: `Spider-Man Spider-Verse.jpg`, `Spider-Man Spider-Verse_background.jpg`;
folders: `Spider-Man Spider-Verse/poster.jpg`, `Spider-Man Spider-Verse/background.jpg`.
Replaced images, protected.txt (`Collections/<name>`) and the staging cleanup work as for movies and shows.
AURA 1.1.0 also has a setting to save images without applying them in Plex; see
[Should AURA also change Plex?](#should-aura-also-change-plex).

### Waiting for a collection

A collection image whose collection doesn't exist yet (no matching asset, no Plex collection with that name) isn't
thrown away after `hold_hours`. It stays in staging and goes in on the first run after the collection exists, for
example once Kometa makes it (Kometa skips collections below its `minimum_items`, so a series where you own one movie
often has none). It's posted to Discord once ("waiting for their collection"). To drop one, delete it from staging.

### Collections AURA creates

When you save a MediUX collection set and AURA finds no Plex collection with TMDb's name for it, AURA creates one
itself, and locks the Collection field of the items it adds. TMDb's names usually end in "Collection" ("The Avengers
Collection") while Kometa's don't ("The Avengers"), so if Kometa manages your collections you get duplicates.

With `aura_collections = delete` (needs `[paths] aura_db`):
- collections AURA created (AURA's database lists them) don't count when matching, so the images go to Kometa's
  collection of the same name without "Collection", or [wait](#waiting-for-a-collection) until Kometa makes it;
- they are deleted from Plex once they are 10 minutes old (AURA has finished with them). Only collections AURA's
  database says it created, and only if the title still matches; protect one with `Collections/<name>`;
- before deleting, the collection's items are noted; afterwards, any whose Collection field is still locked is
  unlocked, so Plex and Kometa can still edit it. Only the lock changes. Each run that deleted something posts once.

AURA may create the same collection again the next time it saves that set; the next run deletes it again.

## Leftovers from an older set

A **leftover** is an image from artwork you used before, which the new artwork has nothing for. This part cleans those up. It's
optional and off until you turn it on.

The hand-off replaces image by image. Without this option, an item that had a poster, background and season
posters from one set, and then gets a set with only a poster, keeps the old background and season posters: a mix of
two sets.

Set `[paths] aura_db` to AURA's database (`AURA.db` in AURA's config folder) and, after an item's new images are
handed off, the script reads which set each image type was saved from and what that set contains. Per type (poster,
background, logo, square art, season posters and backdrops, title cards):

| In AURA you… | Kometa's image of that type |
|---|---|
| chose it from a set | kept if the set has it, removed if not (e.g. `Season03` when the set has seasons 1-2). Title cards: only in the seasons the set has title cards for, so a set for season 1 leaves your specials alone |
| chose it, but no set has one yet (AURA's "Future" line) | kept until a set has one |
| saved a [standalone image](#standalone-images-and-images-from-more-than-one-set) for that spot | kept, whatever the set has (1.8.7) |
| didn't choose it | kept: it isn't from that set (before 1.7.0 it was removed when no saved set had that type, so a poster-only set removed your background) |

Removed images go to `replaced/<date>/` like replaced ones (kept 14 days). Never touched: items AURA has no saved
set for, protected items and images, collections, items whose images are still waiting in staging, items where
an image the set should give isn't in Kometa's folder yet, and title cards and season images of a show with an
`episodes.txt` line unless the whole set came in with that run (1.8.5). Only items that get a new set from now on are cleaned.

**To turn it on in Docker**, add two lines to the hand-off in your compose file: one under `environment:` and one under
`volumes:` (use your own AURA config folder on the left):
```yaml
    environment:
      - HANDOFF_AURA_DB=/aura-config/AURA.db
    volumes:
      - /srv/aura/config:/aura-config:ro          # ":ro" means it can read the folder but not change it
```
Then apply it:
```
docker compose up -d aura-kometa-handoff
```
`--check` shows whether it can read it. Without Docker, set `aura_db` under `[paths]` in `aura-handoff.ini` to the full path of
`AURA.db`.

### Leftovers in Plex

**Why it's needed.** Kometa doesn't show an asset by itself: it *uploads* it to Plex, and Plex keeps the uploaded
image. When an asset is later removed, Kometa has nothing to upload, does nothing, and Plex goes on showing the old
image. So without this step a removed leftover (an old background, a season the new set doesn't have) is gone from
Kometa's folder but still on screen in Plex.

**How it works** (`leftovers_in_plex = reset`, the default):
1. Right after a leftover is moved to `replaced/`, the hand-off finds its place in Plex by the item's folder: the
   movie or show, the season (`Season02`), or the episode (`S02E05`).
2. It looks at that image's list in Plex (the same list as *Edit → Poster* in Plex Web). If the selected image is an
   **upload** (what Kometa put there), it selects one of **Plex's own** instead: the agent's choice first, else
   another image from the metadata source (TMDb, TVDB…), else, for an episode, Plex's frame from the video. Uploads
   are never deleted, and nothing else changes.
3. If Plex already shows its own image, or Plex doesn't have that season or episode, there's nothing to do.
4. If Plex can't be reached, it tries again on the next runs (for `keep_replaced_days`).

The log then says `Plex: put Plex's own image back for leftover Anime/Show (2020)_Season02 (…)`. Items with Kometa
**overlays** (title cards, posters with ratings) fit in too: Kometa's next overlay run sees the asset is gone and
builds the overlay on Plex's own image.

**If it happens anyway.** Plex keeps showing a removed image when:

| Case | What you see | Fix |
|---|---|---|
| Plex has no image of its own for it (only uploads) | Discord: "removed leftover(s) still show in Plex", and `still shows the removed image` in the log | In Plex: *Edit → Poster* (or *Background*) and pick another, or *Refresh Metadata* to fetch the agent's; or put an asset you like in Kometa's folder |
| It was removed by a version before 1.8.0, or with `leftovers_in_plex = keep` | the old image in Plex, no file in Kometa's folder | `--reset-plex "<Library>/<folder name>_<image>"`, e.g. `--reset-plex "Anime/Mobile Suit Gundam Unicorn RE0096 (2016)_Season00"`. Several at once are fine. Removed leftovers are listed in the log (`removed leftover …`) and kept in `replaced/<date>/<library>/` |
| You deleted an asset yourself | the same | the same: `--reset-plex` |
| A Plex app still shows the old image, Plex Web the new one | | the app's own image cache: reopen the app or clear its cache |

`--reset-plex` refuses an image whose asset is still in Kometa's folder: Kometa owns that one, and a reset would only
last until Kometa uploads the asset again. Try it with `--dry-run` first: it shows which image it would pick.

## Standalone images, and images from more than one set

In AURA **one set owns each image type** of an item. A show can have its posters from one set and its title cards from
another, but not title cards from two sets: saving title cards from a second set takes the type away from the first,
and [leftover cleanup](#leftovers-from-an-older-set) then follows the second. A **standalone image** is the exception:
AURA saves it for one spot (season 2's poster, the title card of S01E03) next to the set, and Auto Download doesn't
replace it with the set's image.

| You want | Do this |
|---|---|
| an image a creator uploaded on its own, not in a set | Pick it under *Standalone images* on the item's page in AURA. The hand-off places it like any other image and cleanup keeps it. Nothing else to do |
| one image from **another set** (the set you use has a wrong title card, say) | Don't save the second set for it. Put the image in Kometa's folder yourself and protect it, [as below](#one-image-from-another-set) |
| images for a season your set doesn't have (specials by another creator, say) | The same: [as below](#one-image-from-another-set), one `protected.txt` line for each image |

**What the hand-off does with them** (with [leftover cleanup](#leftovers-from-an-older-set) turned on, 1.8.7 or newer):
- A standalone image saved in AURA is never a leftover, also when the saved set has nothing for that spot. Before
  1.8.7 it was moved to `replaced/` the next time an image of that item came in; use 1.8.7 or newer if you save any.
- A standalone title card doesn't make the set count for that card's season, so other cards you have there stay too.
- It goes through [episode matching](#special-cases-episodestxt) like the set's cards: its number is TMDb's.
- If you delete it in AURA, it's an ordinary image again: the next cleanup removes it if your set has no image there
  (and has that type, and for title cards that season).

**Downloading the set again:** AURA's download window replaces standalone images with the set's own, unless you turn on
*Keep Standalone Images* in that window. Auto Download always keeps them.

### One image from another set

Say your set's card for season 10, episode 6 is wrong, and another set has the right one.

1. **Get the image.** Open the other set on the MediUX website and download the one image to your computer.
2. **Check its number.** MediUX numbers episodes like TMDb. Look up which number *your* Plex has for that episode title;
   specials often differ.
3. **Protect the spot first**, so nothing replaces the image between two steps. In `protected.txt`:
   ```
   # title card from another set: the saved set's card is for the wrong episode
   TV Shows/Show Name (2010)_S10E06
   ```
4. **Put the image in Kometa's folder** under that name, next to the others: `TV Shows/Show Name (2010)_S10E06.jpg`
   (with `layout = folders`: `TV Shows/Show Name (2010)/S10E06.jpg`). Remove an older file with the same name and
   another extension (`.png`, `.webp`), or Kometa may pick that one.
5. **Leave the first set as it is in AURA**, with Auto Download on if you like. New versions of the set are placed
   everywhere except on the protected spot. When the set brings an image for it, Discord tells you once that it wasn't
   applied; that's expected.

Kometa applies the image on its next run. The image doesn't update by itself: if its creator changes it, repeat step 4.

*For people who write scripts (skip this otherwise):* AURA's API can save an image from any set as a standalone image, which keeps it known to AURA (and lets
it auto-update): `POST /api/download/queue/item` with the item, an empty `poster_sets` list and the image in `assets`,
see AURA's API documentation. Then `protected.txt` isn't needed for a hand-off of 1.8.7 or newer.

## Protecting your own artwork

If you made a poster yourself and don't want AURA's to replace it, add a line to a text file called `protected.txt`. If the file
doesn't exist yet, make it. In Docker it goes in the folder you mapped to `/data` (`/srv/aura-kometa-handoff` in the example);
without Docker, next to the script. Lines that start with `#` are notes for yourself:
```
# the whole item: poster, background, seasons, title cards
Movies/Alien (1979)
# one image only
TV Shows/Severance (2022)_Season01
```
Use the Plex library name and the media folder name, plus `_background`, `_Season01` or `_S01E02` for one image. A
protected image that already exists is left as it is and posted to Discord once; missing images of a protected item
are still added. Remove the line and AURA's image is used on the next run, if it's still in staging.

**Title cards that print the wrong number:** MediUX title card sets are numbered like TMDb, and many cards print
"Season x | Episode y" on the image. When your library numbers the show differently (a special that TMDb counts as a
regular episode, a pilot split in two, DVD order), [episode matching](#special-cases-episodestxt) puts each card on the right
episode, but the number printed on the card is still TMDb's. The script can't change what an image shows. If you fix
those cards yourself (edit the number, or make a card for an episode the set doesn't have), protect each one with a
`_S01E02` line so a new download of the set doesn't put the originals back. `--fix-episodes` leaves protected cards
where they are too.

## Should AURA also change Plex?

AURA applies the images in Plex as soon as you save them, as well as writing them to the staging folder. With this
script that's harmless: Kometa applies the same image from your assets on its next run, so you see the new artwork
straight away and it stays.

If you'd rather have only Kometa change your artwork (for example because Kometa adds overlays), give AURA a Plex
token that can read your libraries but not change them: a separate Plex account that your libraries are shared with.
AURA then saves the images but its changes in Plex fail (it reports them as failed and retries them), and Kometa
applies them at its next run.

**AURA 1.1.0 and later** can save images without applying them in Plex (an "apply images" preference, stored as `ApplyImages`): turn applying off and AURA only saves, so you no longer need the separate account. Its log then says "images saved only".

## Placeholders: no repeat downloads

*New in 1.9.0. Off unless you turn it on.*

**What it solves.** AURA's Auto Download checks your saved sets. When a video file changed (you replaced it with a better
copy, renamed it, or moved it to another drive), AURA downloads that item's images again, even though the images are the
same. Since version 1.4.4, AURA skips that download if the image it saved earlier is still in its save folder. But the
hand-off empties that folder, so AURA never finds the image and downloads it again.

**What it does.** With placeholders on, the hand-off still copies each image to Kometa's folder. Then, instead of
deleting AURA's copy, it shrinks it to a **placeholder**: a file with the same name that holds only the short line AURA
adds to the end of every image it saves (45 bytes). There's no picture in it. AURA recognizes its line and treats the
image as saved.

**How it works, step by step:**

1. AURA saves an image in the staging folder and adds its short line to the end of the file.
2. At its next run, the hand-off copies the image to Kometa's folder.
3. It then shrinks the file in the staging folder to that line. The name and place stay the same.
4. Later your video file changes. AURA's Auto Download looks for the image, finds a file with its own line on it, and
   downloads nothing.
5. If the image changes on MediUX, AURA downloads the new one over the placeholder. The hand-off sees a picture again
   and starts over at step 2.

The hand-off tells a placeholder from an image by what's in the file, so a placeholder is never copied to Kometa.

| What happens | What you get |
|---|---|
| Your video file changes, the image on MediUX doesn't | AURA finds the placeholder and downloads nothing |
| The creator updates the image on MediUX | AURA downloads it over the placeholder, and the hand-off passes it on as usual |
| You save another set in AURA | the same: the new images replace the placeholders |
| You remove an image from Kometa's folder | its placeholder is removed within about an hour, so AURA may download it again the next time something changes |
| A movie's or show's folder gets a new name | the images are copied to the new name in Kometa's folder (AURA set to name folders by TMDb ID; by folder name, AURA downloads them again) |

The first run with placeholders on also makes one for each image AURA has saved that is already in Kometa's folder, so
you don't have to download anything again first. That needs `[paths] aura_db` and the name templates from
[step 1](#1-set-up-aura-to-save-images). With other templates, only newly handed-off images get one. Collection images
don't get placeholders, because AURA doesn't download those again for a changed video file.

**What you need:**

- AURA **1.4.4 or later**
- in AURA's settings, **Apply Images to Media Server** turned **off** (see [above](#should-aura-also-change-plex)). With it
  on, AURA always downloads again, and placeholders change nothing.

**Turn it on:**

1. Open `aura-handoff.ini` and add this line under `[options]`:

   ```ini
   placeholders = on
   ```

   Or, in Docker, add this to the container's `environment:` and recreate the container:

   ```yaml
   - HANDOFF_PLACEHOLDERS=on
   ```

2. Wait for the next run (15 minutes at most), then look at the log:

   ```bash
   docker logs --tail 20 aura-kometa-handoff
   ```

   You should see a line like this (the numbers are your own):

   ```text
   placeholders: made 18291 for 1300 item(s) already in Kometa's folder
   ```

From then on, the images in AURA's staging folder that won't open in a picture viewer are placeholders. That's normal:
the real images are in Kometa's asset folder. Each one takes one block on your disk (usually 4 KB), so 18,000 need about 77 MB.

**Turn it off:** set `placeholders = off` (or remove the Docker line). The next run removes all placeholders.

> **Going back to a version before 1.9.0?** Turn placeholders off first and wait for one run. Older versions don't know
> them and would copy them to Kometa's folder as if they were images.

## Files it keeps

In the `data` folder (`/data` in Docker, the script's folder for the ZIP):

| File | What |
|---|---|
| `aura-handoff.ini` | your settings |
| `protected.txt` | protected items, if you made one |
| `state.json` | what has been handed off, reported, has a placeholder and is waiting for its collection, so each image is copied and posted once. Delete it and the next run checks everything again (identical files aren't copied twice) |
| `replaced/<date>/<library>/` | assets it replaced, named `<name> [YYYY-MM-DD HHMM].<ext>`, kept 14 days. To undo, copy one back under its original name |
| `replaced/<date>/Unplaced/` | images that couldn't be placed within `hold_hours`, named after their staging path |
| `.lock` | stops two runs at once |
| `.last-run` | when the last run finished; the Docker healthcheck reads it |

## Troubleshooting

**First step for any problem:** run `--check` ([how](#4-test-it)). Lines marked `FIX` tell you what to change.

| Message | What to do |
|---|---|
| A single title card or season poster you added in AURA disappeared again | it was a standalone image and the hand-off is older than 1.8.7: update, copy it back from `replaced/<date>/`, see [Standalone images](#standalone-images-and-images-from-more-than-one-set) |
| All title cards changed after you saved a second set for one episode | the second set now owns the title cards: save the first set's title cards again in AURA, then see [One image from another set](#one-image-from-another-set) |
| `not found in Plex by TMDb ID` | The item isn't in that Plex library, or Plex matched it to another TMDb entry. Fix the match in Plex; the image is retried every run |
| `unexpected file name` | AURA's name templates differ from [step 1](#1-set-up-aura-to-save-images) |
| `'X' in staging isn't a handled Plex library or one of its root folders` (`--check`) | The top folder isn't a Plex library's name or root folder name, or `[libraries]` leaves that library out. Only collection images in it are used |
| `in no library or collection folder` | The image isn't in a `<library>/<TMDb ID>/` or collection folder; check AURA's name templates |
| `waiting for its collection` | No collection with that name exists yet; it goes in once one does. Delete it from staging to drop it |
| `skipped …: comes from the newer …` | AURA saved the same image twice; the newer one was used |
| AURA downloads the same images again after every file change | turn on [placeholders](#placeholders-no-repeat-downloads) |
| Images in AURA's staging folder are 45 bytes and don't open | they're [placeholders](#placeholders-no-repeat-downloads); the real images are in Kometa's folder |
| `no Plex url/token` | Set `kometa_config` to Kometa's `config.yml`, or fill in `[plex]` |
| `Plex: HTTP Error 401` | The token is wrong or expired |
| Copied, but Plex doesn't show it | Kometa applies assets on its next run. Check that `asset_directory` covers the folder and `layout` matches `asset_folders` ([Kometa's page about assets](https://kometa.wiki/en/latest/kometa/guides/assets/)) |
| `special case, waiting for episodes.txt: …` | The show's title cards are numbered differently from your library. Add a line to `episodes.txt`: [step by step](#deciding-what-to-write-step-by-step), [examples](#worked-examples) |
| `episodes.txt line N: … line skipped` | That line has a typo; the message says what. Common: a missing space after `:`, or ranges of different lengths on both sides of `=` |
| A title card is on the wrong episode | The show needs (another) `episodes.txt` line. Fix the line, then `--fix-episodes --dry-run` and `--fix-episodes` to move cards already placed |
| A show's cards never arrive, no message | Its line says `skip`, or the cards are listed `skipped … (episodes.txt: not used)` in the log |
| `Plex: … still shows the removed image` | Plex has nothing of its own to go back to: pick an image in Plex, see [Leftovers in Plex](#leftovers-in-plex) |
| `Plex: couldn't reset … yet` | Plex didn't answer; it's tried again on the next runs |
| `--reset-plex …: the asset is still in Kometa's folder` | Remove the asset first (it's Kometa's image while it's there), or replace it there |
| `Permission denied` | The script's user can't write to the assets folder; use `docker exec -u <uid>:<gid>` or fix the folder's owner |

## How releases are tested and promoted

There are two channels:

| Channel | Branch | Image tag | What it is |
|---|---|---|---|
| Development | `develop` | `:develop` | The next version, while it's being tested |
| Stable | `main` | `:latest` and version numbers such as `:1.9.0` | What most people should run |

A new version reaches stable like this:

1. The change goes to `develop`, and the automated tests run.
2. The version is tagged in the development repository, which builds a `:develop` image and a pre-release.
3. That build is used for real for **at least 72 hours**. It has to run without errors and do what it was changed to
   do.
4. If something is wrong, the fix goes into a new build, and the 72 hours start again.
5. Then the maintainer approves it, and the tested commit, unchanged, is promoted: `main` moves to it, and the stable
   image, release and wiki are published.

Changes to the documentation alone don't change the program, so they can go to both branches without this wait.

The `:develop` image is for people who want to help test. It can have faults that haven't been found yet.

## Questions and feedback

- **Setting up AURA itself** (connecting your media server, MediUX, saving images): see [AURA's docs](https://mediux-team.github.io/aura/),
  including its [Kometa page](https://mediux-team.github.io/aura/kometa/).
- **Setting up Kometa itself** (installing it, `config.yml`, assets, when it runs): see [Kometa's wiki](https://kometa.wiki/en/latest/).
- **Setting up the hand-off:** follow the [setup steps](https://github.com/mediux-team/aura-kometa-handoff#install) in this
  repository ([Install](#install), then [Quick start](#quick-start)).

Found a bug? [Report a problem](https://github.com/mediux-team/aura-kometa-handoff/issues/new?template=bug_report.yml): the form asks where it happened, about
your setup and for your logs, so it can be looked into without a round of questions. Remove passwords and tokens first,
because reports are public. Have an idea? [Suggest it](https://github.com/mediux-team/aura-kometa-handoff/issues/new?template=idea.yml). For questions, or just to say hi, come to [#repo-chat](https://discord.gg/bEDxMuupYX) on my Discord server,
or message me there: [fa11en82](https://discord.com/users/495083764758872064).

## License

MIT. It started in [kometa-base](https://github.com/fa11en82/kometa-base). Stable releases are published on the MediUX
team's GitHub. Not affiliated with Kometa or Plex.

<p align="center"><a href="https://github.com/fa11en82"><img src="https://raw.githubusercontent.com/fa11en82/fa11en82/main/assets/f8.png" alt="fa11en82 logo" width="160"></a></p>
