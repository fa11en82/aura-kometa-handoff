#!/usr/bin/env python3
"""aura-kometa-handoff.py: hand the images AURA saves over to Kometa's asset folders, under Kometa's names.

AURA (https://github.com/mediux-team/aura) downloads MediUX posters, backgrounds, season posters and title
cards. With "Save images locally" and the name templates in the README, it saves them by TMDb ID:

    <staging>/<Plex library>/<TMDb ID>/poster.jpg | background.jpg | Season01.jpg | S01E02.jpg

Kometa finds assets by the media's FOLDER name, which often isn't the Plex title, so AURA can't save straight
into Kometa's asset folders. This script asks Plex which item has that TMDb ID and what its folder is called,
then copies each image to the name Kometa looks for:

    layout = flat     (asset_folders: false)   Alien (1979).jpg, Alien (1979)_background.jpg,
                                               Severance (2022)_Season01.jpg, Severance (2022)_S01E02.jpg
    layout = folders  (asset_folders: true)    Alien (1979)/poster.jpg, Alien (1979)/background.jpg,
                                               Severance (2022)/Season01.jpg, Severance (2022)/S01E02.jpg

Kometa then applies them on its next run. Safety:
- An asset it replaces (same name, any image extension) is moved to replaced/<date>/ and kept 14 days.
- Items listed in protected.txt are never replaced (missing images are still added).
- Images it can't place (TMDb ID not in Plex, unexpected file name, in no library or collection folder) are
  posted to Discord once and retried every run for hold_hours (24 by default), then moved to replaced/<date>/Unplaced/.
- If AURA saved the same image twice in one go (the same collection under two library folders), the newest wins.
- Staging files are deleted as soon as they are handed off (staging_days = 0, the default since 1.3.0).
- Placeholders (optional, 1.9.0, [options] placeholders = on): instead of deleting a handed-off image from staging,
  leave a tiny file in its place, so AURA (1.4.4 or later) sees it's saved and doesn't download it again. See README.md.
- Leftovers (optional, needs [paths] aura_db): when a movie or show gets a new set, its older images that the new
  set doesn't cover (a background, Season03, an old title card) are moved to replaced/ too. See README.md.

Collections (NEW, needs AURA 1.1.0 or later): AURA saves collection images as
<save path>/{{LibraryFolderName}}/{{Title}}/collection-poster, collection-backdrop and collection-square.<ext>
({{LibraryFolderName}} is a folder name on disk, e.g. "movies", not the Plex library name). Any folder in staging
that holds collection-* images is read as a collection named after that folder; collection-square is skipped
(Kometa doesn't use square art). Older AURA versions don't save collection images, so this part has nothing to do.
Collection images go to Kometa's collection asset folder ([options] collections), under the name of the
matching Kometa collection asset or Plex collection (of the same library first). A collection image whose
collection doesn't exist yet waits in staging, with no time limit, and goes in once the collection exists.
Optional ([options] aura_collections = delete, needs aura_db): Plex collections AURA creates itself are ignored and
deleted, so only Kometa's count; the movies' Collection field is left unlocked. See README.md.

Library folders: a staging top folder is a Plex library by its name, or by the name of one of the library's root
folders (AURA's {{LibraryFolderName}}, e.g. "movies-4k" for /data/movies-4k in "4K Movies").

Item folders (1.7.0): <TMDb ID>, the item's media folder name (AURA's {{FolderName}}), or <TMDb ID>-<edition>.
Image names: poster, background, logo, square, SeasonNN, SeasonNN_background, SNNENN (thumb is left alone).
Special cases (1.7.0, needs a TMDb API key): season/episode images whose numbering doesn't match the library's
(DVD/TVDB order, specials that are regular episodes) wait in staging until a line in episodes.txt says how they go;
--fix-episodes re-sorts ones an older version already placed. See README.md.

    python3 aura-kometa-handoff.py --check       # test the settings, Plex and the folders; changes nothing
    python3 aura-kometa-handoff.py --dry-run     # show what it would do; changes nothing, posts nothing
    python3 aura-kometa-handoff.py               # do it once (run it every 15 minutes)
    python3 aura-kometa-handoff.py --loop        # keep running, every INTERVAL (the Docker image does this)
    docker run --rm … aura-kometa-handoff --once # one run in the image (any argument replaces its --loop)

Settings come from aura-handoff.ini next to this script (or --config FILE, or HANDOFF_CONFIG), and every setting
can also be given as an environment variable, which wins: HANDOFF_<SETTING> (HANDOFF_STAGING, HANDOFF_AURA_DB,
HANDOFF_HOLD_HOURS…), HANDOFF_PLEX_URL / HANDOFF_PLEX_TOKEN, HANDOFF_LIBRARIES ("Movies=Movies; 4K Movies=Movies").
See README.md.
Needs Python 3.8+ and nothing else (PyYAML is used if it's installed, but isn't required). Linux, macOS, Windows
(on Windows, aura-handoff.bat runs it; see README.md).
"""
import argparse, configparser, datetime, json, os, pathlib, re, shutil, signal, sys, threading, time, urllib.parse, urllib.request
try:
    import fcntl                                          # Linux, macOS
except ImportError:                                       # Windows
    fcntl = None
    import msvcrt

VERSION = "1.9.0"
CHANNEL = ""                 # the development repository's release workflow writes "develop" here; stable builds have none
VERSION_NAME = VERSION + (f"-{CHANNEL}" if CHANNEL else "")
HERE = os.path.dirname(os.path.realpath(__file__))
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".jfif")   # compared lower-case, so .JPG counts too
NAME = re.compile(r"^(poster|background|logo|square|Season\d{2,}(_background)?|S\d{2,}E\d{2,})$")
ALIAS = {"backdrop": "background", "clearlogo": "logo", "square_art": "square", "squareArt": "square"}   # staged -> Kometa


def norm_name(name):
    """a staged file name (no extension) in Kometa's spelling: aliases, and AURA's default season background names
    (season1-backdrop, season-specials-backdrop) and unpadded season names (season1, Season1)"""
    name = ALIAS.get(name, name)
    if re.fullmatch(r"(?i)season[-_ ]?specials?[-_]backdrop", name):
        return "Season00_background"
    m = re.fullmatch(r"(?i)season[-_ ]?(\d+)([-_](?:backdrop|background))?", name)
    if m:
        return f"Season{int(m.group(1)):02d}" + ("_background" if m.group(2) else "")
    return name
THUMB = re.compile(r"^thumb$")       # AURA saves it; Kometa has no thumb asset: left in staging to age out
COLL = "Collections"   # staging folder name for collections, and how protected.txt / messages name them
COLL_NAME = re.compile(r"^(collection-)?(poster|backdrop|background|logo|square)$")
COLL_FILE = re.compile(r"^collection-(poster|backdrop|background|logo|square)$")   # marks a collection image anywhere
COLL_SKIP = re.compile(r"^$")                                           # (1.7.0: Kometa uses collection square art too)
ORDER_WORDS = re.compile(r"\b(dvd|absolute|tvdb|anidb|production|chronological|alternate order|alt order)\b", re.I)
WEBHOOK_RE = re.compile(r"https://(?:discord|discordapp)\.com/api/webhooks/[^\s'\"]+")


if hasattr(sys.stdout, "reconfigure"):                   # a title the console/log can't show must not stop the run
    sys.stdout.reconfigure(errors="replace")


def log(msg):
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def relpath(path, start):
    """relative path with / on every system: state.json and messages look the same on Windows"""
    return os.path.relpath(path, start).replace(os.sep, "/")


def db_uri(path):
    """read-only SQLite URI for a file path (drive letters and spaces work on Windows too)"""
    return pathlib.Path(path).resolve().as_uri() + "?mode=ro"


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def take_lock(path):
    """an open, locked file, or None if another run holds the lock"""
    f = open(path, "a+")
    try:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except OSError:
        f.close()
        return None


# ---------------------------------------------------------------------------------------------- settings
def env_name(section, key):
    """environment variable for a setting: HANDOFF_<KEY>, HANDOFF_PLEX_<KEY> for [plex], HANDOFF_TMDB_<KEY> for [tmdb]"""
    return f"HANDOFF_{section.upper() + '_' if section in ('plex', 'tmdb') else ''}{key.upper()}"


def default_config():
    return os.environ.get("HANDOFF_CONFIG") or os.path.join(HERE, "aura-handoff.ini")


class Settings:
    def __init__(self, path, explicit=False):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str                       # keep library names' case
        if path and os.path.exists(path):
            cp.read(path, encoding="utf-8")
        elif explicit:
            sys.exit(f"settings file not found: {path}")
        def g(sec, key, d=""):
            v = os.environ.get(env_name(sec, key))
            if v is not None and v.strip():
                return v.strip()                   # environment wins over the file
            return (cp.get(sec, key, fallback=d) or d).strip()
        self.file = path if path and os.path.exists(path) else None
        docker = os.environ.get("HANDOFF_DOCKER") == "1"   # the image: Kometa's config folder is mounted at /kometa
        self.staging = g("paths", "staging", "/aura-staging")
        self.assets = g("paths", "assets", "/kometa/assets" if docker else "/config/assets")
        self.kometa_config = g("paths", "kometa_config", "/kometa/config.yml" if docker else "/config/config.yml")
        self.data = g("paths", "data", "/data" if docker else HERE)
        self.plex_url = g("plex", "url")
        self.plex_token = g("plex", "token")
        self.layout = g("options", "layout", "flat").lower()
        if self.layout not in ("flat", "folders"):
            sys.exit("layout must be flat or folders")
        self.keep_days = int(g("options", "keep_replaced_days", "14"))
        sd = g("options", "staging_days", "0").lower()
        self.staging_days = None if sd in ("never", "-1") else int(sd)    # None = never delete
        self.aura_db = g("paths", "aura_db")                               # AURA.db, read-only; "" = no leftovers
        self.webhook = g("options", "discord_webhook", "kometa")
        self.collections = g("options", "collections", "Collections")   # folder under assets; "." = assets itself
        hh = g("options", "hold_hours", "24").lower()
        self.hold_hours = None if hh in ("never", "-1", "0") else float(hh)     # None = keep retrying forever
        lp = g("options", "leftovers_in_plex", "reset").lower()
        if lp not in ("reset", "keep"):
            sys.exit("leftovers_in_plex must be reset or keep")
        self.leftovers_in_plex = lp
        self.aura_collections = g("options", "aura_collections", "keep").lower()
        if self.aura_collections not in ("keep", "delete"):
            sys.exit("aura_collections must be keep or delete")
        # [libraries] <Plex library name> = <folder under assets> ; empty section: every library, same name
        self.libraries = dict(cp.items("libraries")) if cp.has_section("libraries") else {}
        for part in re.split(r"[;\n]", os.environ.get("HANDOFF_LIBRARIES", "")):   # "Movies=Movies; 4K Movies=Movies"
            if "=" in part:
                k, v = part.split("=", 1)
                if k.strip():
                    self.libraries[k.strip()] = v.strip()
        self.state = os.path.join(self.data, "state.json")
        self.protected = os.path.join(self.data, "protected.txt")
        self.episodes = os.path.join(self.data, "episodes.txt")
        self.tmdb_key_setting = g("tmdb", "apikey") or os.environ.get("HANDOFF_TMDB_APIKEY", "").strip()
        em = g("options", "episode_matching", "on").lower()
        self.episode_matching = em not in ("off", "no", "false", "0")
        fs = g("options", "fetch_skipped", "on").lower()
        self.fetch_skipped = fs not in ("off", "no", "false", "0")
        ph = g("options", "placeholders", "off").lower()
        self.placeholders = ph in ("on", "yes", "true", "1")
        self.replaced = os.path.join(self.data, "replaced")
        self._kometa = None

    def library_dir(self, lib):
        """asset folder for a Plex library, or None if the library isn't handled"""
        if not self.libraries:
            return os.path.join(self.assets, lib)
        if lib not in self.libraries:
            return None
        return os.path.join(self.assets, self.libraries[lib]) if self.libraries[lib] else self.assets

    def collections_dir(self):
        return self.assets if self.collections in ("", ".") else os.path.join(self.assets, self.collections)

    def kometa(self):
        """Kometa's config.yml as a dict (PyYAML), or as text for the simple fallback reader"""
        if self._kometa is None:
            try:
                text = open(self.kometa_config, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
            try:
                import yaml
                self._kometa = yaml.safe_load(text) or {}
            except ImportError:
                self._kometa = text
            except Exception:
                self._kometa = text
        return self._kometa

    def kometa_value(self, section, key):
        k = self.kometa()
        if isinstance(k, dict):
            v = (k.get(section) or {}).get(key)
            v = "" if v is None else str(v)
        else:
            sec = re.search(rf"^{section}:.*?(?=^\S|\Z)", k, re.S | re.M)
            m = re.search(rf"^\s+{key}:[ \t]*(\S*)", sec.group(0) if sec else "", re.M)
            v = (m.group(1) if m else "").strip("'\"")
        m = re.fullmatch(r"<<(\w+)>>", v)                # Kometa's <<NAME>> = environment KOMETA_NAME
        if m:
            v = os.environ.get(f"KOMETA_{m.group(1).upper()}", "")
        return v

    def tmdb_key(self):
        """TMDb API key: [tmdb] apikey / HANDOFF_TMDB_APIKEY, else Kometa's tmdb apikey"""
        return self.tmdb_key_setting or self.kometa_value("tmdb", "apikey")

    def plex(self):
        url = self.plex_url or self.kometa_value("plex", "url")
        tok = self.plex_token or self.kometa_value("plex", "token")
        if not url or not tok:
            sys.exit("no Plex url/token: set them in [plex] or point kometa_config at Kometa's config.yml")
        return url.rstrip("/"), tok

    def aura_webhook(self):
        """the Discord webhook AURA itself posts to (AURA Settings → Notifications), read-only from AURA.db; "" if
        aura_db isn't set or AURA has no enabled Discord notification"""
        if not self.aura_db:
            return ""
        try:
            import sqlite3
            c = sqlite3.connect(db_uri(self.aura_db), uri=True, timeout=10)
            try:
                row = c.execute("select value from Config where key = 'Notifications.Providers'").fetchone()
            finally:
                c.close()
            for prov in json.loads(row[0]) if row else []:
                url = ((prov.get("Discord") or {}).get("Webhook") or "").strip()
                if prov.get("Enabled") and WEBHOOK_RE.fullmatch(url):
                    return url
        except Exception as e:
            log(f"couldn't read AURA's Discord webhook ({type(e).__name__}: {e}); using Kometa's")
        return ""

    def discord_source(self):
        """(webhook, where it came from)"""
        w = self.webhook
        if w.lower() in ("", "none", "off", "no"):
            return "", "off"
        if w.lower() == "aura":
            url = self.aura_webhook()
            if url:
                return url, "AURA's Discord notification"
            return self.kometa_webhook(), "Kometa's config (AURA has no Discord notification, or aura_db isn't set)"
        if w.lower() != "kometa":
            return w, "discord_webhook"
        return self.kometa_webhook(), "Kometa's config"

    def discord(self):
        return self.discord_source()[0]

    def kometa_webhook(self):
        k = self.kometa()
        if isinstance(k, dict):
            hooks = k.get("webhooks") or {}
            for key in ("run_end", "error", "changes"):
                for v in hooks.get(key) if isinstance(hooks.get(key), list) else [hooks.get(key)]:
                    if isinstance(v, str) and WEBHOOK_RE.fullmatch(v.strip()):
                        return v.strip()
            return ""
        sec = re.search(r"^webhooks:.*?(?=^\S|\Z)", k, re.S | re.M)
        m = WEBHOOK_RE.search(sec.group(0) if sec else "")
        return m.group(0) if m else ""


# ------------------------------------------------------------------------------------------------- Plex
class Plex:
    def __init__(self, s):
        self.url, self.token = s.plex()

    def get(self, path):
        r = urllib.request.Request(self.url + path, headers={"X-Plex-Token": self.token, "Accept": "application/json"})
        return json.loads(urllib.request.urlopen(r, timeout=120).read())["MediaContainer"]

    def send(self, method, path):
        r = urllib.request.Request(self.url + path, method=method,
                                   headers={"X-Plex-Token": self.token, "Accept": "application/json"})
        urllib.request.urlopen(r, timeout=120).read()


def aura_created(s):
    """[(rating key, title, created_at)] of the Plex collections AURA created itself (AURA.db CreatedCollections);
    empty unless aura_collections = delete and aura_db is set"""
    if s.aura_collections != "delete" or not s.aura_db:
        return []
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        if not c.execute("select 1 from sqlite_master where name = 'CreatedCollections'").fetchone():
            return []                                     # AURA before 1.1: never creates collections
        return [tuple(r) for r in c.execute("select rating_key, title, created_at from CreatedCollections")]
    finally:
        c.close()


class Folders:
    """TMDb ID -> media folder name(s), per library; Plex is asked only when there is something to hand off."""
    def __init__(self, plex):
        self.plex, self.sections, self.ids, self.cache = plex, None, {}, {}

    def sections_by_title(self):
        if self.sections is None:
            self.sections = {d["title"]: d for d in self.plex.get("/library/sections").get("Directory", [])}
        return self.sections

    def library_of(self, top, s):
        """the Plex library a staging top folder belongs to: its name (any case), or the name of one of its root
        folders (AURA's {{LibraryFolderName}}); None if neither, or the library isn't handled ([libraries])"""
        secs = self.sections_by_title()
        hits = {t for t in secs if t.casefold() == top.casefold()}
        if not hits:
            hits = {t for t, d in secs.items() for loc in d.get("Location", [])
                    if loc["path"].replace("\\", "/").rstrip("/").split("/")[-1].casefold() == top.casefold()}
        lib = hits.pop() if len(hits) == 1 else None
        if lib is None and top in s.libraries:
            lib = top                                     # listed in [libraries] by that exact name
        return lib if lib and s.library_dir(lib) is not None else None

    def _load(self, lib):
        if lib in self.ids:
            return
        ids, sec, every = {}, self.sections_by_title().get(lib), []
        if sec:
            for it in self.plex.get(f"/library/sections/{sec['key']}/all?includeGuids=1").get("Metadata", []):
                every.append(it)
                for g in it.get("Guid", []):
                    if g["id"].startswith("tmdb://"):
                        ids.setdefault(g["id"][7:], []).append(it)
        self.ids[lib] = ids
        self.every = getattr(self, "every", {})
        self.every[lib] = every

    def folder_names(self, it):
        """media folder name(s) of one Plex item"""
        rk = it["ratingKey"]
        if rk not in self.cache:
            out = []
            if it["type"] == "movie":
                for media in it.get("Media", []):
                    for part in media.get("Part", []):
                        out.append(part["file"].replace("\\", "/").split("/")[-2])
            else:
                for loc in self.plex.get(f"/library/metadata/{rk}")["Metadata"][0].get("Location", []):
                    out.append(loc["path"].replace("\\", "/").rstrip("/").split("/")[-1])
            self.cache[rk] = sorted(set(out))
        return self.cache[rk]

    def items(self, lib, tmdb):
        self._load(lib)
        return self.ids[lib].get(tmdb, [])

    def get(self, lib, tmdb, edition=None):
        """folder names (several if the same movie is in the library twice, e.g. two editions). edition: None = every
        item; "" = only items without an edition; a name = only that edition (compared loosely)"""
        its = self.items(lib, tmdb)
        if edition is not None:
            its = [it for it in its if loose(it.get("editionTitle") or "") == loose(edition)]
        return sorted({n for it in its for n in self.folder_names(it)})

    def by_folder(self, lib, folder):
        """(TMDb ID or None, Plex item) of the item whose media folder is <folder>, or (None, None)"""
        self._load(lib)
        base = loose(re.sub(r"\s*[\(\[\{].*$", "", folder))
        year = re.search(r"\((\d{4})\)", folder)
        cands = [it for it in self.every[lib] if base and any(loose(it.get(k) or "") == base
                 for k in ("title", "originalTitle", "titleSort"))]
        if year:
            cands += [it for it in self.every[lib] if str(it.get("year")) == year.group(1) and it not in cands]
        for it in cands[:60]:
            if folder in self.folder_names(it):
                tm = next((g["id"][7:] for g in it.get("Guid", []) if g["id"].startswith("tmdb://")), None)
                return tm, it
        return None, None

    def resolve(self, lib, key):
        """a staging item folder -> (folder names, TMDb ID or None, Plex item or None, how) or ([], None, None, reason).
        <TMDb ID>: every item with that ID. <Kometa folder name>: that folder. <TMDb ID>-<edition> (or
        "<TMDb ID> {edition-X}"): that edition only; "<TMDb ID>-" with nothing after it: the item without an edition."""
        ck = ("resolve", lib, key)
        if ck in self.cache:
            return self.cache[ck]
        out = None
        if key.isdigit():
            its = self.items(lib, key)
            names = self.get(lib, key)
            out = (names, key, its[0] if its else None, "TMDb ID") if names else ([], None, None, "TMDb ID not in Plex")
        else:
            tm, it = self.by_folder(lib, key)
            if it:
                out = ([key], tm, it, "folder name")
            else:
                m = re.fullmatch(r"(\d+)\s*(?:[-_]\s*(.*)|\{edition-(.*)\})", key)
                if m and self.items(lib, m.group(1)):
                    ed = (m.group(2) if m.group(2) is not None else m.group(3) or "").strip()
                    names = self.get(lib, m.group(1), ed)
                    its = [i for i in self.items(lib, m.group(1)) if loose(i.get("editionTitle") or "") == loose(ed)]
                    out = (names, m.group(1), its[0] if its else None, f"edition {ed!r}" if ed else "no edition") \
                        if names else ([], None, None, f"no item with TMDb ID {m.group(1)} and edition {ed!r} in Plex")
        self.cache[ck] = out = out or ([], None, None, f"no item with the folder {key!r} in Plex")
        return out


NO_COLL = "no Kometa collection asset or Plex collection named "   # such images wait for their collection


def loose(t):
    return re.sub(r"[^0-9a-z]", "", t.casefold())


def kometa_name(title):
    """the file name Kometa uses for a collection asset: characters not allowed in file names removed, the rest
    kept as it is ("Alien / Predator" -> "Alien  Predator", with two spaces, like Kometa)"""
    return re.sub(r'[\\/:*?"<>|]', "", title).strip().rstrip(".")


class Collections:
    """collection key from staging (title or TMDb collection ID) -> Kometa collection asset name"""
    def __init__(self, s, folders):
        self.s, self.folders, self.assets, self.titles, self.cache = s, folders, None, None, {}

    def _load(self):
        if self.assets is not None:
            return
        d, self.assets = self.s.collections_dir(), set()
        for n in os.listdir(d) if os.path.isdir(d) else []:
            b, e = os.path.splitext(n)
            if self.s.layout == "folders" and os.path.isdir(os.path.join(d, n)):
                self.assets.add(n)
            elif e.lower() in IMG_EXT:
                self.assets.add(re.sub(r"_background$", "", b))
        self.titles = set()                                # (title, library)
        try:
            made = {r[0] for r in aura_created(self.s)}    # AURA's own collections don't count (aura_collections)
        except Exception as e:
            log(f"couldn't read AURA's created collections ({type(e).__name__}: {e})"); made = set()
        for lib, sec in self.folders.sections_by_title().items():   # every library: collection assets are shared
            for c in self.folders.plex.get(f"/library/sections/{sec['key']}/collections").get("Metadata", []):
                if c["ratingKey"] not in made:
                    self.titles.add((c["title"], lib))

    def tmdb_name(self, cid):
        key = self.s.kometa_value("tmdb", "apikey")
        if not key:
            return None
        try:
            r = urllib.request.urlopen(f"https://api.themoviedb.org/3/collection/{cid}?api_key={key}", timeout=30)
            return json.loads(r.read()).get("name")
        except Exception as e:
            log(f"TMDb lookup of collection {cid} failed ({type(e).__name__})")
            return None

    def match(self, titles, lib=None):
        """first title that matches an existing asset or a Plex collection (of lib first, when known):
        (name, how) or (None, reason)"""
        for t in list(titles):
            if re.search(r"\s+collection$", t, re.I):
                titles.append(re.sub(r"\s+collection$", "", t, flags=re.I))
        for t in titles:
            if kometa_name(t) in self.assets:
                return (kometa_name(t), "existing asset")
            hits = sorted(a for a in self.assets if loose(a) == loose(t))
            if len(hits) == 1:
                return (hits[0], "existing asset")
            if len(hits) > 1:
                return (None, f"several Kometa assets match {t!r}: {', '.join(hits)}")
            ph = sorted({p for p, l in self.titles if loose(p) == loose(t) and l == lib}) if lib else []
            if not ph:
                ph = sorted({p for p, l in self.titles if loose(p) == loose(t)})
            if len(ph) == 1:
                return (kometa_name(ph[0]), "new")
            if len(ph) > 1:
                return (None, f"several Plex collections match {t!r}")
        return (None, NO_COLL + repr(titles[0]))

    def get(self, key, lib=None):
        """(asset name, how) or (None, reason). The folder name is tried as a name first (AURA names the folder by
        the collection's title, which can be digits, e.g. "300"); only if nothing matches is a numeric folder name
        looked up as a TMDb collection ID."""
        if (key, lib) in self.cache:
            return self.cache[(key, lib)]
        self._load()
        out = self.match([key], lib)
        if not out[0] and key.isdigit():
            n = self.tmdb_name(key)
            if n:
                out = self.match([n], lib)
        self.cache[(key, lib)] = out
        return out


# ------------------------------------------------------------------------------------- episode matching
# MediUX sets are numbered like TMDb; the library may follow TVDB, DVD order or its own. A show is a "special case"
# when its season/episode images can't safely be copied by number; those wait until episodes.txt says how.
CARD = re.compile(r"^(?:S(\d+)E(\d+)|Season(\d+)(_background)?)$")


def card(name):
    """("ep", s, e) | ("season", s) | ("season_bg", s) for a Kometa image name, else None"""
    m = CARD.match(name)
    if not m:
        return None
    if m.group(1) is not None:
        return ("ep", int(m.group(1)), int(m.group(2)))
    return ("season_bg" if m.group(4) else "season", int(m.group(3)))


def card_name(c):
    if c[0] == "ep":
        return f"S{c[1]:02d}E{c[2]:02d}"
    return f"Season{c[1]:02d}" + ("_background" if c[0] == "season_bg" else "")


def parse_range(text):
    """'S00E01-S00E03' / 'S00E01-E03' / 'S00E01-03' / 'S00E01' / 'Season01' -> [card]; ValueError if not valid"""
    t = text.strip()
    m = re.fullmatch(r"S(\d+)E(\d+)(?:\s*-\s*(?:S(\d+))?E?(\d+))?", t, re.I)
    if m:
        s1, e1 = int(m.group(1)), int(m.group(2))
        if m.group(4) is None:
            return [("ep", s1, e1)]
        s2, e2 = int(m.group(3) or s1), int(m.group(4))
        if s2 != s1 or e2 < e1:
            raise ValueError(f"a range stays in one season and counts up: {t}")
        return [("ep", s1, e) for e in range(e1, e2 + 1)]
    m = re.fullmatch(r"Season\s*(\d+)(?:\s*-\s*(?:Season\s*)?(\d+))?", t, re.I)
    if m:
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if b < a:
            raise ValueError(f"a range counts up: {t}")
        return [("season", n) for n in range(a, b + 1)]
    raise ValueError(f"not an episode (S01E02), range (S00E01-S00E03) or season (Season01): {t}")


def load_episode_rules(s):
    """episodes.txt: '<Library>/<folder name> [set <MediUX set ID>]: number|tmdb|skip; <cards> = <cards>|skip; …'
    -> {(library, folder): [(set id or None, mode, {card: card or None}, line number)]}; problems are logged"""
    out = {}
    if not os.path.exists(s.episodes):
        return out
    for i, raw in enumerate(open(s.episodes, encoding="utf-8"), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        head, sep, rest = line.rpartition(": ")
        m = re.fullmatch(r"([^/]+)/(.+?)(?:\s*\[set\s+(\d+)\])?\s*", head) if sep else None
        if not m:
            log(f"episodes.txt line {i}: expected '<Library>/<folder name>: …', skipped"); continue
        mode, mapping, bad = "number", {}, None
        for part in [p.strip() for p in rest.split(";") if p.strip()]:
            if part.lower() in ("number", "tmdb", "skip"):
                mode = part.lower(); continue
            a, eq, b = part.partition("=")
            try:
                if not eq:
                    raise ValueError(f"not number, tmdb, skip or '<cards> = <cards>': {part}")
                src = parse_range(a)
                if b.strip().lower() == "skip":
                    for c in src:
                        mapping[c] = None
                    continue
                dst = parse_range(b)
                if len(src) != len(dst):
                    raise ValueError(f"{len(src)} on the left, {len(dst)} on the right: {part}")
                for x, y in zip(src, dst):
                    mapping[x] = y
                    if x[0] == "season":                  # a season's background follows its poster
                        mapping[("season_bg", x[1])] = ("season_bg", y[1])
            except ValueError as e:
                bad = str(e); break
        if bad:
            log(f"episodes.txt line {i}: {bad}; line skipped"); continue
        out.setdefault((m.group(1).strip(), m.group(2).strip()), []).append((m.group(3), mode, mapping, i))
    return out


def tmdb_get(s, path):
    key = s.tmdb_key()
    r = urllib.request.urlopen(f"https://api.themoviedb.org/3{path}{'&' if '?' in path else '?'}api_key={key}", timeout=30)
    return json.loads(r.read())


class Episodes:
    """the episodes of a show in Plex and on TMDb, and where each TMDb-numbered image belongs in Plex"""
    TMDB_DAYS = 7

    def __init__(self, s, plex):
        self.s, self.plex, self.plex_cache, self.tmdb_cache = s, plex, {}, {}

    def plex_eps(self, rk):
        """[{s, e, tmdb, date, title}] of a Plex show"""
        if rk not in self.plex_cache:
            out = []
            for e in self.plex.get(f"/library/metadata/{rk}/allLeaves?includeGuids=1").get("Metadata", []):
                tm = next((g["id"][7:] for g in e.get("Guid", []) if g["id"].startswith("tmdb://")), None)
                out.append({"s": e.get("parentIndex"), "e": e.get("index"), "tmdb": tm,
                            "date": e.get("originallyAvailableAt"), "title": e.get("title") or ""})
            self.plex_cache[rk] = out
        return self.plex_cache[rk]

    def tmdb_eps(self, tid):
        """{(s, e): {id, date, title}} from TMDb, cached in <data>/cache for TMDB_DAYS days"""
        if tid in self.tmdb_cache:
            return self.tmdb_cache[tid]
        cdir = os.path.join(self.s.data, "cache")
        cf = os.path.join(cdir, f"tmdb-tv-{tid}.json")
        try:
            if time.time() - os.path.getmtime(cf) < self.TMDB_DAYS * 86400:
                with open(cf, encoding="utf-8") as f:
                    d = {tuple(map(int, k.split("x"))): v for k, v in json.load(f).items()}
                self.tmdb_cache[tid] = d
                return d
        except (OSError, ValueError):
            pass
        d = {}
        for sea in tmdb_get(self.s, f"/tv/{tid}").get("seasons", []):
            for e in tmdb_get(self.s, f"/tv/{tid}/season/{sea['season_number']}").get("episodes", []):
                d[(sea["season_number"], e["episode_number"])] = {"id": str(e["id"]), "date": e.get("air_date"),
                                                                  "title": e.get("name") or ""}
        os.makedirs(cdir, exist_ok=True)
        write_text(cf, json.dumps({f"{a}x{b}": v for (a, b), v in d.items()}))
        self.tmdb_cache[tid] = d
        return d

    def identity(self, rk, tid):
        """{TMDb (s, e): Plex (s, e)} for every TMDb episode found in Plex: by TMDb episode ID, else by an air date
        only one Plex episode has, else by air date and a matching title"""
        peps, out = self.plex_eps(rk), {}
        by_id = {p["tmdb"]: p for p in peps if p["tmdb"]}
        by_date = {}
        for p in peps:
            by_date.setdefault(p["date"], []).append(p)
        for se, t in self.tmdb_eps(tid).items():
            p = by_id.get(t["id"])
            if not p and t["date"]:
                c = by_date.get(t["date"], [])
                if len(c) == 1:
                    p = c[0]
                else:
                    c = [x for x in c if loose(x["title"]) == loose(t["title"])]
                    p = c[0] if len(c) == 1 else None
            if p and p["s"] is not None and p["e"] is not None:
                out[se] = (p["s"], p["e"])
        # an episode not found (different air date) between two found neighbours of the same TMDb season that sit
        # in one Plex season with exactly one number free between them: that number
        have, taken = {(p["s"], p["e"]) for p in peps}, set(out.values())
        for (a, b) in sorted(self.tmdb_eps(tid)):
            if (a, b) in out or a == 0:
                continue
            lo, hi = out.get((a, b - 1)), out.get((a, b + 1))
            if lo and hi and lo[0] == hi[0] and hi[1] - lo[1] == 2:
                mid = (lo[0], lo[1] + 1)
                if mid in have and mid not in taken:
                    out[(a, b)] = mid; taken.add(mid)
        return out


def aura_sets(s, lib, tmdb):
    """[(MediUX set ID, set title, creator, image types)] of the sets AURA saved for an item (newest first); [] without aura_db"""
    if not s.aura_db or not tmdb:
        return []
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        rows = c.execute("select p.set_id, p.title, p.creator, i.season_poster_selected, i.titlecard_selected "
                         "from SavedItems i join PosterSets p on p.id = i.poster_set_id where i.tmdb_id = ? and "
                         "i.library_title = ? order by i.last_downloaded desc", (str(tmdb), lib)).fetchall()
    except Exception:
        return []
    finally:
        c.close()
    return [(str(r[0]), r[1] or "", r[2] or "", ("season posters " if r[3] else "") + ("titlecards" if r[4] else ""))
            for r in rows if r[3] or r[4]]


def episode_plan(s, eps, rules, lib, folder, tmdb, item, cards):
    """where a show's season/episode images go: ({card: target card or None (skip)}, None) to place them, or
    (None, info) when it's a special case with no episodes.txt line (they wait in staging)"""
    sets = aura_sets(s, lib, tmdb)
    set_ids = {x[0] for x in sets}
    rule = None
    for sid, mode, mapping, ln in rules.get((lib, folder), []):
        if sid is None or sid in set_ids:
            if rule is None or (sid and not rule[0]):     # a line for this set beats a line for every set
                rule = (sid, mode, mapping, ln)
    ident = None
    def identity():
        nonlocal ident
        if ident is None:
            ident = eps.identity(item["ratingKey"], tmdb) if (eps and tmdb and item and item.get("type") == "show") else {}
        return ident
    def season_of(n):
        """the Plex season(s) holding TMDb season n's episodes: those with at least a fifth of them (a stray episode
        or two doesn't move a season); specials (Season00) stay specials: their episodes scatter on both sides"""
        if n == 0:
            return [0]
        got = [p[0] for (a, b), p in identity().items() if a == n]
        if not got:
            return []
        main = sorted({x for x in set(got) if got.count(x) >= 0.2 * len(got)})
        return main or sorted(set(got))
    if rule:
        sid, mode, mapping, ln = rule
        out = {}
        for c in cards:
            if c in mapping:
                out[c] = mapping[c]
            elif mode == "skip":
                out[c] = None
            elif mode == "tmdb":
                if c[0] == "ep":
                    p = identity().get((c[1], c[2]))
                    if p:
                        out[c] = ("ep",) + p
                    elif eps and tmdb and (c[1], c[2]) in eps.tmdb_eps(tmdb):
                        out[c] = None     # a TMDb episode Plex doesn't have (yet): its number is another episode's
                    else:
                        out[c] = c        # not a TMDb episode either: by number
                else:
                    ss = season_of(c[1])
                    out[c] = (c[0], ss[0]) if ss else c
            else:
                out[c] = c
        return out, None
    if not (eps and tmdb and item and item.get("type") == "show"):
        return {c: c for c in cards}, None
    reasons, diffs = [], []
    try:
        idt = identity()
    except Exception as e:
        log(f"episode matching for {lib}/{folder} failed ({type(e).__name__}: {e}); copying by number")
        return {c: c for c in cards}, None
    have = {(p["s"], p["e"]): p for p in eps.plex_eps(item["ratingKey"])}
    for c in sorted(cards):
        if c[0] == "ep":
            p = idt.get((c[1], c[2]))
            if p and p != (c[1], c[2]):
                diffs.append((c, ("ep",) + p))
        elif c[0] == "season":
            ss = season_of(c[1])
            if ss and ss != [c[1]]:
                diffs.append((c, ("season", ss[0]) if len(ss) == 1 else ("seasons", ss)))
    if diffs:
        reasons.append(f"{len(diffs)} image(s) belong to a different Plex episode or season than their number says")
    for sid, title, creator, kinds in sets:
        m = ORDER_WORDS.search(title)
        if m:
            reasons.append(f"the set's title says {m.group(0)!r}")
    if not reasons:
        return {c: c for c in cards}, None
    def label(c):
        if c[0] == "seasons":
            return "Seasons " + ", ".join(f"{n:02d}" for n in c[1])
        if c[0] == "ep":
            t = have.get((c[1], c[2]))
            return card_name(c) + (f" “{t['title']}”" if t else " (not in Plex)")
        return card_name(c)
    return None, {"reasons": reasons, "sets": sets, "diffs": [(label(a), label(b)) for a, b in diffs],
                  "cards": len(cards)}


# --------------------------------------------------------------------------------------------- hand-off
def asset_key(folder, name):
    """Kometa's flat name without extension; also how protected.txt and messages name an image"""
    return folder if name == "poster" else f"{folder}_{name}"


def target(s, libdir, folder, name):
    """(directory, file name without extension) Kometa looks for"""
    if s.layout == "folders":
        return os.path.join(libdir, folder), name
    return libdir, asset_key(folder, name)


_index = {}
def old_versions(directory, stem):
    """every image in directory named <stem>.<any image extension, any case>"""
    if directory not in _index:
        idx = {}
        for n in os.listdir(directory) if os.path.isdir(directory) else []:
            b, e = os.path.splitext(n)
            if e.lower() in IMG_EXT:
                idx.setdefault(b, []).append(n)
        _index[directory] = idx
    return [os.path.join(directory, n) for n in _index[directory].get(stem, [])]


def same_file(a, b):
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as x, open(b, "rb") as y:
        while True:
            p, q = x.read(1 << 20), y.read(1 << 20)
            if p != q:
                return False
            if not p:
                return True


def keep_old(s, lib, path):
    """move a replaced asset to replaced/<today>/<lib>/<name> [YYYY-MM-DD HHMM].<ext>; never overwrite"""
    now = datetime.datetime.now()
    keep = os.path.join(s.replaced, f"{now:%Y-%m-%d}", lib)
    os.makedirs(keep, exist_ok=True)
    b, e = os.path.splitext(os.path.basename(path))
    if s.layout == "folders":
        b = f"{os.path.basename(os.path.dirname(path))}_{b}"
    t, i = os.path.join(keep, f"{b} [{now:%Y-%m-%d %H%M}]{e}"), 2
    while os.path.exists(t):
        t, i = os.path.join(keep, f"{b} [{now:%Y-%m-%d %H%M}] {i}{e}"), i + 1
    shutil.move(path, t)


def load_protected(s):
    """protected.txt: '<Library>/<folder name>' (the whole item) or '<Library>/<folder name>_Season01' (one image)"""
    out = set()
    if os.path.exists(s.protected):
        for line in open(s.protected, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if line:
                out.add(line)
    return out


def protected_by(prot, lib, key):
    for p in prot:
        plib, _, pname = p.partition("/")
        if plib == lib and (key == pname or key.startswith(pname + "_")):
            return p
    return None


def prune_replaced(s):
    if not os.path.isdir(s.replaced):
        return
    cutoff = datetime.date.today() - datetime.timedelta(days=s.keep_days)
    for d in os.listdir(s.replaced):
        try:
            day = datetime.date.fromisoformat(d)
        except ValueError:
            continue
        if day < cutoff:
            shutil.rmtree(os.path.join(s.replaced, d))
            log(f"deleted replaced/{d} (older than {s.keep_days} days)")


# ------------------------------------------------------------------------------------------ placeholders
# With "Apply Images to Media Server" off, AURA (1.4.4+) doesn't download an image again just because the video file
# changed, if the image it saved is still in its save folder. It recognizes its own files by the line it adds at the
# end. A placeholder is only that line, without the picture: AURA sees the image as saved, and it takes no room.
# When AURA does save a new version it writes over the placeholder, and that's a normal image to hand off.
STUB_TAG = re.compile(rb"\n(?:aura|AURA):\d{8}T\d{6}\.\d{9}Z:[0-9a-f]{12}$")
STUB_CHECK = 3600         # seconds between checks that Kometa still has the images behind the placeholders


def is_stub(path):
    """is this staging file a placeholder?"""
    try:
        if os.path.getsize(path) > 64:
            return False
        with open(path, "rb") as f:
            return bool(STUB_TAG.fullmatch(f.read()))
    except OSError:
        return False


def make_stub(path):
    """shrink a handed-off image to its placeholder, in place (same owner and permissions); False if AURA didn't save it"""
    with open(path, "r+b") as f:
        f.seek(max(0, os.path.getsize(path) - 64))
        m = STUB_TAG.search(f.read())
        if not m:
            return False
        f.seek(0); f.write(m.group(0)); f.truncate()
    return True


def note_stub(state, reld, lib, key, folders, stem, name):
    """remember where a staged image went: name = its name in Kometa's folder, "" when Kometa doesn't use it"""
    e = state.setdefault("stubs", {}).setdefault(reld, {})
    e.update(lib=lib, key=key, folders=list(folders) or e.get("folders", []))
    if norm_name(stem) == name:
        e.get("map", {}).pop(stem, None)
    else:
        e.setdefault("map", {})[stem] = name


def aura_paths(s):
    """"id" or "folder" when AURA's name templates are the README's (<Plex library>/<TMDb ID or folder name>/<name>),
    else None: only then it's known where AURA looks for a saved image"""
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        t = dict(c.execute("select key, value from Config where key like 'Images.SaveImagesLocally.NameTemplates.%'"))
    finally:
        c.close()
    t = {k.rsplit(".", 1)[-1]: v.strip('"').lstrip("/") for k, v in t.items()}
    sn = "{{SeasonNumber}}"
    want = {"Poster": "poster", "Backdrop": "background", "SeasonPoster": f"Season{sn}", "Titlecard": f"S{sn}E{{{{EpisodeNumber}}}}"}
    return next((how for how, var in (("id", "TMDBID"), ("folder", "FolderName"))
                 if all(t.get(k) == "{{LibraryTitle}}/{{" + var + "}}/" + v for k, v in want.items())), None)


def fill_stubs(s, state, folders):
    """the first run with placeholders on: one for every image AURA has saved that is already in Kometa's folder"""
    import sqlite3
    how = aura_paths(s)
    if not how:
        log("placeholders: AURA's name templates aren't the README's, so only new images get one"); return folders
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        saved = sorted({(r[0], str(r[1])) for r in c.execute("select library_title, tmdb_id from SavedItems")})
    finally:
        c.close()
    fixed = {"poster": "poster", "backdrop": "background", "logo": "logo", "square_art": "square"}
    tag = f"\naura:{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%S}.000000000Z:{'0' * 12}".encode()
    n = shows = 0
    for lib, tmdb in saved:
        libdir = s.library_dir(lib)
        if libdir is None:
            continue
        folders = folders or Folders(Plex(s))
        names, _, _, _ = folders.resolve(lib, tmdb)
        if not names:
            continue
        keys = {}
        for src in (aura_plan(s, lib, tmdb) or {}, aura_standalone(s, lib, tmdb)):
            for t, ks in src.items():
                if isinstance(ks, set):
                    keys.setdefault(t, set()).update(ks)
        made = 0
        for sub, fs in ([(tmdb, names)] if how == "id" else [(f, [f]) for f in names]):
            d = os.path.join(s.staging, lib, sub)
            for t, k in [(t, k) for t, ks in keys.items() for k in ks]:
                m = re.fullmatch(r"S(\d+)(?:E(\d+))?", k)
                if t in fixed: name = fixed[t]
                elif m and m.group(2): name = f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"
                elif m: name = f"Season{int(m.group(1)):02d}" + ("_background" if t == "season_backdrop" else "")
                else: continue
                if not any(old_versions(*target(s, libdir, f, name)) for f in fs):
                    continue                              # not in Kometa's folder: AURA may fetch it
                if any(os.path.exists(os.path.join(d, name + e)) for e in IMG_EXT):
                    continue
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, name + ".jpg"), "wb") as f:
                    f.write(tag)
                note_stub(state, f"{lib}/{sub}", lib, sub, fs, name, name); made += 1
        n += made; shows += bool(made)
    log(f"placeholders: made {n} for {shows} item(s) already in Kometa's folder")
    return folders


def check_stubs(s, state, folders, now):
    """keep the placeholders true to Kometa's folder: an image that's gone there loses its placeholder, so AURA may
    save it again; a media folder that was renamed gets its images under the new name"""
    if now - state.get("stubs_at", 0) < STUB_CHECK:
        return folders
    stubs, gone, moved = state.setdefault("stubs", {}), 0, 0
    for reld, e in list(stubs.items()):
        d = os.path.join(s.staging, reld)
        files = [f for f in os.listdir(d) if os.path.splitext(f)[1].lower() in IMG_EXT and is_stub(os.path.join(d, f))] \
            if os.path.isdir(d) else []
        if not files:
            if not os.path.isdir(d):
                stubs.pop(reld)
            continue
        libdir = s.library_dir(e["lib"])
        if libdir is None:
            continue
        folders = folders or Folders(Plex(s))
        names, _, _, _ = folders.resolve(e["lib"], e["key"])
        if not names:
            continue                                      # not in Plex right now (being moved, say): leave it
        for fn in files:
            stem = os.path.splitext(fn)[0]
            name = e.get("map", {}).get(stem, norm_name(stem))
            if not name or any(old_versions(*target(s, libdir, f, name)) for f in names):
                continue
            old = next((v[0] for f in e["folders"] if f not in names for v in [old_versions(*target(s, libdir, f, name))] if v), None)
            if old:                                       # renamed folder: AURA won't save it again, so copy it here
                for f in names:
                    tdir, st = target(s, libdir, f, name)
                    os.makedirs(tdir, exist_ok=True)
                    dst = os.path.join(tdir, st + os.path.splitext(old)[1])
                    shutil.copyfile(old, dst + ".part"); os.replace(dst + ".part", dst)
                    _index.setdefault(tdir, {})[st] = [os.path.basename(dst)]
                    log(f"folder renamed: copied {relpath(old, s.assets)} -> {relpath(dst, s.assets)}"); moved += 1
            else:
                os.remove(os.path.join(d, fn)); gone += 1
        e["folders"] = names
    if gone:
        log(f"placeholders: removed {gone}, their images are no longer in Kometa's folder")
    state["stubs_at"] = now
    return folders


def drop_stubs(s, state):
    """placeholders were turned off: remove them all"""
    n = 0
    for reld in state.pop("stubs", {}):
        d = os.path.join(s.staging, reld)
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            if is_stub(os.path.join(d, fn)):
                os.remove(os.path.join(d, fn)); n += 1
    state.pop("stubs_at", None)
    log(f"placeholders are off: removed {n}")


def clean_staging(s, state, is_library=lambda name: True):
    """delete staging files handed off more than staging_days ago (0 = this run) and unchanged since"""
    if s.staging_days is None:
        return
    cutoff, n, stubs = time.time() - s.staging_days * 86400, 0, 0
    for rel, at in list(state["done_at"].items()):
        if at > cutoff:
            continue
        src = os.path.join(s.staging, rel)
        try:
            st = os.stat(src)
            if [int(st.st_mtime), st.st_size] != state["done"].get(rel):
                continue                                   # AURA saved a newer version: handled normally
            if s.placeholders and rel.rpartition("/")[0] in state.get("stubs", {}) and make_stub(src):
                stubs += 1
            else:
                os.remove(src)
            n += 1
        except FileNotFoundError:
            pass
        state["done"].pop(rel, None)
        state["done_at"].pop(rel, None)
    for root, dirs, files in os.walk(s.staging, topdown=False) if os.path.isdir(s.staging) else []:
        if root == s.staging:
            continue
        name = os.path.basename(root)
        if os.path.dirname(root) == s.staging and (name == COLL or is_library(name)):
            continue                                       # keep library folders and Collections
        try:
            os.rmdir(root)                                 # only succeeds when empty
        except OSError:
            pass
    if n:
        log((f"staging: cleared {n} handed-off file(s)" if not s.staging_days
             else f"staging: cleared {n} file(s) handed off more than {s.staging_days} days ago")
            + (f", {stubs} left as placeholder(s)" if stubs else ""))


def expire_reported(s, state, dry_run):
    """reported images (not in Plex, unexpected name, stray) wait hold_hours in staging; placed sooner (handed off,
    or moved/deleted by you): forgotten. Still there after that: moved to replaced/<today>/Unplaced/ as
    "<staging path with / as ' - '> [YYYY-MM-DD HHMM].<ext>" (deleted with the rest of replaced/ after keep_replaced_days)"""
    now, out = time.time(), []
    at = state.setdefault("reported_at", {})
    for rel in state["reported"]:
        at.setdefault(rel, now)                           # reported by an older version: the clock starts now
    for rel in list(at):
        src = os.path.join(s.staging, rel)
        if rel not in state["reported"] or not os.path.isfile(src):
            if not dry_run:
                at.pop(rel, None)
                if rel in state["reported"]:
                    state["reported"].remove(rel)
            continue
        if s.hold_hours is None or now - at[rel] < s.hold_hours * 3600:
            continue
        if dry_run:
            log(f"would move unplaced {rel} out of staging (reported {s.hold_hours:g} h ago)"); continue
        stamp = datetime.datetime.now()
        keep = os.path.join(s.replaced, f"{stamp:%Y-%m-%d}", "Unplaced")
        os.makedirs(keep, exist_ok=True)
        b, e = os.path.splitext(rel.replace("/", " - "))
        t, i = os.path.join(keep, f"{b} [{stamp:%Y-%m-%d %H%M}]{e}"), 2
        while os.path.exists(t):
            t, i = os.path.join(keep, f"{b} [{stamp:%Y-%m-%d %H%M}] {i}{e}"), i + 1
        shutil.move(src, t)
        at.pop(rel); state["reported"].remove(rel); out.append(rel)
        log(f"moved unplaced {rel} out of staging after {s.hold_hours:g} h (kept in replaced/{stamp:%Y-%m-%d}/Unplaced)")
    return out


AURA_COLL_MIN_AGE = 600   # seconds: leave a collection AURA just created alone until it has finished with it


def remove_aura_collections(s, plex, prot, dry_run):
    """aura_collections = delete: delete the Plex collections AURA created; afterwards unlock the Collection field of
    their items if it is still locked (AURA locks it when it adds them), so Plex and Kometa can edit it.
    Only the lock is changed. Returns [(title, items)]"""
    out = []
    try:
        made = aura_created(s)
    except Exception as e:
        log(f"couldn't read AURA's created collections ({type(e).__name__}: {e})"); return out
    def locked(it):
        return any(f.get("name") == "collection" and f.get("locked") for f in it.get("Field", []))
    for rk, title, created in made:
        try:
            t = datetime.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", str(created))
                                                .replace(" +00:00", "+00:00").replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=datetime.timezone.utc)
            if time.time() - t.timestamp() < AURA_COLL_MIN_AGE:
                continue
        except ValueError:
            pass
        try:
            m = plex.get(f"/library/metadata/{rk}")["Metadata"][0]
        except Exception:
            continue                                      # already gone
        if m.get("type") != "collection" or m.get("title") != title:
            continue                                      # rating key now belongs to something else
        if protected_by(prot, COLL, kometa_name(title)):
            continue
        kids = [k["ratingKey"] for k in plex.get(f"/library/collections/{rk}/children").get("Metadata", [])]
        if dry_run:
            log(f"would delete collection {title!r} (made by AURA, {len(kids)} item(s)) and unlock their Collection field"); continue
        plex.send("DELETE", f"/library/collections/{rk}")
        unlocked = 0
        for k in kids:
            try:
                it = plex.get(f"/library/metadata/{k}")["Metadata"][0]
                if not locked(it):
                    continue
                typ = {"movie": 1, "show": 2, "season": 3, "episode": 4}.get(it.get("type"), 1)
                plex.send("PUT", f"/library/sections/{m.get('librarySectionID')}/all?type={typ}&id={k}&collection.locked=0")
                if locked(plex.get(f"/library/metadata/{k}")["Metadata"][0]):
                    log(f"collection {title!r}: couldn't unlock the Collection field of {it.get('title')!r}")
                else:
                    unlocked += 1
            except Exception as e:
                log(f"collection {title!r}: checking item {k} failed ({type(e).__name__}: {e})")
        log(f"deleted collection {title!r} (made by AURA, {len(kids)} item(s); Collection field unlocked on {unlocked})")
        out.append((title, len(kids)))
    return out


# -------------------------------------------------------------------------------------------- leftovers
LEFT_TYPES = {"poster": "poster_selected", "backdrop": "backdrop_selected",
              "season_poster": "season_poster_selected", "titlecard": "titlecard_selected",
              "logo": "logo_selected", "square_art": "square_art_selected",            # AURA 1.1.2+
              "season_backdrop": "season_backdrop_selected"}


def image_kind(name):
    """(AURA image type, key) for a Kometa image name (poster, background, logo, square, Season01,
    Season01_background, S01E02), else None"""
    if name == "poster": return ("poster", "poster")
    if name == "background": return ("backdrop", "backdrop")
    if name == "logo": return ("logo", "logo")
    if name == "square": return ("square_art", "square_art")
    m = re.fullmatch(r"Season(\d+)(_background)?", name)
    if m: return ("season_backdrop" if m.group(2) else "season_poster", f"S{int(m.group(1))}")
    m = re.fullmatch(r"S(\d+)E(\d+)", name)
    if m: return ("titlecard", f"S{int(m.group(1))}E{int(m.group(2))}")
    return None


def plan_key(c):
    """aura_plan's key for an episode-matching card"""
    return f"S{c[1]}E{c[2]}" if c[0] == "ep" else f"S{c[1]}"


def aura_plan(s, lib, tmdb):
    """per image type: the keys the saved set(s) give, "keep" (types not taken from a saved set, or none yet); None when AURA has no saved set.
    AURA.db: SavedItems = which set each image type of an item was saved from, ImageFiles = what a set holds."""
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        cols = {r[1] for r in c.execute("pragma table_info(SavedItems)")}
        types = {t: col for t, col in LEFT_TYPES.items() if col in cols}     # older AURA: fewer image types
        rows = c.execute("select poster_set_id, " + ", ".join(types.values()) +
                         " from SavedItems where tmdb_id = ? and library_title = ?", (str(tmdb), lib)).fetchall()
        if not rows:
            return None
        have = {}                                         # set id -> {type: keys}
        for sid in {r[0] for r in rows}:
            d = have.setdefault(sid, {})
            for t, sn, en in c.execute("select image_type, image_season_number, image_episode_number from ImageFiles "
                                       "where poster_set_id = ? and item_tmdb_id = ?", (sid, str(tmdb))):
                if t in ("poster", "backdrop", "logo", "square_art"): key = t
                elif t in ("season_poster", "season_backdrop") and sn is not None: key = f"S{sn}"
                elif t == "titlecard" and sn is not None and en is not None: key = f"S{sn}E{en}"
                else: continue
                d.setdefault(t, set()).add(key)
    finally:
        c.close()
    plan = {}
    for i, t in enumerate(types):
        chosen = [r[0] for r in rows if r[1 + i]]
        if chosen:                                        # this type came from a set: only what the set has
            plan[t] = set().union(*(have[sid].get(t, set()) for sid in chosen))
            if not plan[t]:
                plan[t] = "keep"                          # selected, but no set has one yet (AURA's "Future"): keep yours
        else:
            plan[t] = "keep"                              # not taken from any saved set (1.7.0): yours, left alone
    return plan


def aura_standalone(s, lib, tmdb):
    """{image type: keys} of an item's standalone images: AURA keeps each for its own spot next to the saved set (a
    title card by another creator, say). AURA.db: SavedAssets, -1 = no season/episode; {} when AURA is older."""
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        if not c.execute("select 1 from sqlite_master where type = 'table' and name = 'SavedAssets'").fetchone():
            return {}
        rows = c.execute("select image_type, season_number, episode_number from SavedAssets where tmdb_id = ? and "
                         "library_title = ?", (str(tmdb), lib)).fetchall()
    finally:
        c.close()
    out = {}
    for t, sn, en in rows:
        if t in ("season_poster", "season_backdrop"): key = f"S{sn}"
        elif t == "titlecard": key = f"S{sn}E{en}"
        else: key = t
        out.setdefault(t, set()).add(key)
    return out


def item_images(s, libdir, folder):
    """{(type, key): [paths]} of one item's images in Kometa's folder"""
    out = {}
    if s.layout == "folders":
        tdir = os.path.join(libdir, folder)
        old_versions(tdir, "")
        names = {stem: stem for stem in _index[tdir]}
    else:
        tdir = libdir
        old_versions(tdir, "")
        names = {stem: ("poster" if stem == folder else stem[len(folder) + 1:])
                 for stem in _index[tdir] if stem == folder or stem.startswith(folder + "_")}
    for stem, name in names.items():
        k = image_kind(name)
        if k:
            out.setdefault(k, []).extend((os.path.join(tdir, n), stem, name) for n in _index[tdir][stem])
    return tdir, out


def remove_leftovers(s, state, prot, touched, handled, dry_run, epmaps=None, removed=None, rules=None):
    """after an item's new images are in, move its Kometa images the saved AURA set(s) don't cover to replaced/;
    each removed image is added to removed as (library, folder, image name), so Plex's own image can be put back"""
    n, epmaps = 0, epmaps or {}
    removed = removed if removed is not None else []
    for (lib, tmdb), (names, d, reld) in sorted(touched.items()):
        waiting = False                                   # more of this item still to come: clean up later
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            if os.path.splitext(fn)[1].lower() not in IMG_EXT or is_stub(os.path.join(d, fn)):
                continue
            r, st = f"{reld}/{fn}", os.stat(os.path.join(d, fn))
            if r not in handled and state["done"].get(r) != [int(st.st_mtime), st.st_size]:
                waiting = True
        if waiting:
            continue
        try:
            plan = aura_plan(s, lib, tmdb)
            alone = aura_standalone(s, lib, tmdb) if plan else {}
        except Exception as e:
            log(f"leftovers: couldn't read AURA's database ({type(e).__name__}: {e})")
            return n
        if not plan:
            continue
        emap = epmaps.get((lib, tmdb))
        if any((lib, f) in (rules or {}) for f in names) or f"{lib}|{tmdb}" in (state.get("epmapped") or {}):
            # special case: without the whole set in this run (say only its logo came) it isn't known where the
            # set's cards went, and the ones episodes.txt put under other numbers would look like leftovers
            for t in ("titlecard", "season_poster", "season_backdrop"):
                if isinstance(plan.get(t), set) and not (plan[t] | alone.get(t, set())) <= set(emap or {}):
                    plan[t] = "keep"
        if emap:                                          # special case placed by episodes.txt: compare where they went
            for t in ("titlecard", "season_poster", "season_backdrop"):
                if isinstance(plan.get(t), set):
                    plan[t] = {emap.get(k, k) for k in plan[t]} - {None}
                if t in alone:
                    alone[t] = {emap.get(k, k) for k in alone[t]} - {None}
        libdir = s.library_dir(lib)
        for folder in names:
            if f"{lib}/{folder}" in prot:
                continue                                  # whole item protected
            tdir, imgs = item_images(s, libdir, folder)
            missing = [k for t, r in plan.items() if isinstance(r, set) for k in r if (t, k) not in imgs]
            tc = plan.get("titlecard")                    # title cards: only in the seasons the set covers
            tc_seasons = {re.match(r"S(\d+)E", k).group(1) for k in tc} if isinstance(tc, set) else set()
            def leftover(t, k):
                if plan.get(t) == "remove":
                    return True
                if not isinstance(plan.get(t), set) or k in plan[t] or k in alone.get(t, ()):
                    return False
                return t != "titlecard" or re.match(r"S(\d+)E", k).group(1) in tc_seasons
            left = [x for (t, k), xs in imgs.items() for x in xs if leftover(t, k)]
            if not left:
                continue
            if missing:
                log(f"leftovers: {lib}/{folder} left as is, {len(missing)} image(s) of the saved set aren't there yet")
                continue
            for path, stem, name in left:
                show = relpath(path, s.assets)
                if protected_by(prot, lib, asset_key(folder, name)):
                    continue
                if (lib, folder, name) not in removed:
                    removed.append((lib, folder, name))
                if dry_run:
                    log(f"would remove leftover {show} (not in AURA's saved set)"); continue
                keep_old(s, lib, path); n += 1
                _index[tdir][stem] = [x for x in _index[tdir][stem] if x != os.path.basename(path)]
                if not _index[tdir][stem]:
                    del _index[tdir][stem]
                log(f"removed leftover {show} (not in AURA's saved set; kept in replaced/ {s.keep_days} days)")
    return n


# ------------------------------------------------------------------------------------- leftovers in Plex
# Kometa uploads an asset to Plex; when the asset is removed Kometa does nothing more, so Plex keeps showing it.
# Putting one of Plex's own images back (agent artwork, never an upload) makes the leftover disappear in Plex too.
PLEX_LIST = {"poster": "posters", "background": "arts", "logo": "clearLogos", "square": "squareArts"}


def plex_target(folders, lib, folder, name):
    """(rating key, image list) of the Plex movie/show/season/episode an image name belongs to, or (None, why)"""
    _, it = folders.by_folder(lib, folder)
    if not it:
        return None, f"no Plex item with the folder {folder!r} in {lib}"
    rk = it["ratingKey"]
    if name in PLEX_LIST:
        return rk, PLEX_LIST[name]
    m = re.fullmatch(r"Season(\d+)(_background)?", name) or re.fullmatch(r"S(\d+)E(\d+)", name)
    if not m:
        return None, f"{name} isn't an image Plex has"
    se = next((x for x in folders.plex.get(f"/library/metadata/{rk}/children").get("Metadata", [])
               if x.get("index") == int(m.group(1))), None)
    if not se:
        return None, f"Plex has no season {int(m.group(1))}"
    if name.startswith("Season"):
        return se["ratingKey"], "arts" if m.group(2) else "posters"
    ep = next((x for x in folders.plex.get(f"/library/metadata/{se['ratingKey']}/children").get("Metadata", [])
               if x.get("index") == int(m.group(2))), None)
    if not ep:
        return None, f"Plex has no episode {int(m.group(1))}x{int(m.group(2))}"
    return ep["ratingKey"], "posters"


def plex_reset(folders, lib, folder, name, dry_run):
    """put Plex's own image back for one image whose asset is gone -> ("reset" | "already" | "none" | "fail", text)"""
    rk, kind = plex_target(folders, lib, folder, name)
    if rk is None:
        return "already", kind                            # nothing in Plex shows it
    imgs = folders.plex.get(f"/library/metadata/{rk}/{kind}").get("Metadata", [])
    upload = lambda x: str(x.get("ratingKey", "")).startswith("upload://")
    sel = next((x for x in imgs if x.get("selected")), None)
    if not sel or not upload(sel):
        return "already", "Plex already shows its own image"
    own = [x for x in imgs if not upload(x)]
    pick = (next((x for x in own if x["ratingKey"].startswith("metadata://")), None)      # the agent's choice
            or next((x for x in own if x["ratingKey"].startswith("http")), None) or (own[0] if own else None))
    if not pick:
        return "none", "Plex has no image of its own for it"
    if not dry_run:
        folders.plex.send("PUT", f"/library/metadata/{rk}/{kind[:-1]}?url={urllib.parse.quote(pick['ratingKey'], safe='')}")
    return "reset", pick["ratingKey"].split("?")[0][:80]


def reset_leftovers(s, state, folders, removed, dry_run, now):
    """after leftovers are removed: Plex's own image back for each (and for earlier ones that failed); list of
    (image, text) that need the user (Plex has no image of its own)"""
    pend = state.setdefault("plex_reset", {})            # "lib|folder|name" -> first try; retried keep_days
    if not dry_run:
        for lib, folder, name in removed:
            pend.setdefault(f"{lib}|{folder}|{name}", now)
    todo = [k.split("|", 2) for k in pend] if not dry_run else [list(x) for x in removed]
    need = []
    for lib, folder, name in todo:
        key, show = f"{lib}|{folder}|{name}", f"{lib}/{asset_key(folder, name)}"
        try:
            how, text = plex_reset(folders, lib, folder, name, dry_run)
        except Exception as e:
            how, text = "fail", f"{type(e).__name__}: {e}"
        if how == "fail" and not dry_run and now - pend.get(key, now) < s.keep_days * 86400:
            log(f"Plex: couldn't reset {show} yet ({text}); tried again next run"); continue
        if how == "reset":
            log(f"Plex: {'would put' if dry_run else 'put'} Plex's own image back for leftover {show} ({text})")
        elif how == "none" or how == "fail":
            log(f"Plex: {show} still shows the removed image: {text}")
            need.append((show, text))
        if not dry_run:
            pend.pop(key, None)
    return need


def reset_plex_command(s, images, dry_run):
    """--reset-plex: put Plex's own image back for images given as protected.txt names (Anime/Show (2020)_Season02)"""
    folders, bad = Folders(Plex(s)), 0
    for arg in images:
        arg = re.sub(r"\.(jpe?g|png|webp)$", "", arg.strip().strip("/"), flags=re.I)
        lib, _, rest = arg.partition("/")
        base, _, suffix = rest.rpartition("_")
        folder, name = (base, suffix) if base and image_kind(suffix) else (rest, "poster")
        if not lib or not folder:
            log(f"--reset-plex {arg}: expected <Library>/<folder name>[_<image>], e.g. 'TV Shows/Severance (2022)_Season01'")
            bad += 1; continue
        libdir = s.library_dir(lib)
        if libdir:
            _, imgs = item_images(s, libdir, folder)
            if any(n == name for xs in imgs.values() for _, _, n in xs):
                log(f"--reset-plex {arg}: the asset is still in Kometa's folder, so Kometa owns this image; "
                    "remove the asset first (or replace it there)")
                bad += 1; continue
        try:
            how, text = plex_reset(folders, lib, folder, name, dry_run)
        except Exception as e:
            how, text = "fail", f"{type(e).__name__}: {e}"
        msg = {"reset": f"{'would put' if dry_run else 'put'} Plex's own image back ({text})",
               "already": f"nothing to do: {text}"}.get(how, f"not reset: {text}")
        log(f"--reset-plex {lib}/{asset_key(folder, name)}: {msg}")
        bad += how in ("none", "fail")
    return 1 if bad else 0


def post(s, content):
    """True when posted (or Discord is off), False when the post failed and should be tried again"""
    url = s.discord()
    if not url:
        return True
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": f"aura-kometa-handoff/{VERSION}"},
            data=json.dumps({"username": "AURA hand-off", "content": content[:1990]}).encode()), timeout=60)
        return True
    except Exception as e:
        log(f"Discord post failed: {e}")
        return False



def aura_time(v):
    """AURA's timestamp text ('2026-12-16 19:56:09.809852061-07:00') -> epoch seconds, or None"""
    try:
        t = datetime.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", str(v)).replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).timestamp()
    except (TypeError, ValueError):
        return None

# ------------------------------------------------------------------------------------------ skipped images
MEDIUX_IMG = "https://img.mediux.io/assets"
SKIP_NEW_WINDOW = 86400   # first run: only sets AURA downloaded in the last day are checked, older ones are noted as seen


def fetch_skipped(s, state, folders, dry_run, now):
    """AURA saves a title card or season image only when Plex has an episode or season with that exact number, and
    drops the rest without a word. When Plex numbers a show differently (one TMDb season split in two, ...), fetch
    those images from MediUX into staging under their TMDb numbers, so episode matching / episodes.txt place them.
    A set is checked when AURA downloads it; a set with AURA's Auto Download on that had skipped images is checked
    again every run, so images for episodes Plex adds later follow. Returns (folders, [(show, count)])."""
    if not (s.fetch_skipped and s.episode_matching and s.aura_db and s.tmdb_key()):
        return folders, []
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        cols = {r[1] for r in c.execute("pragma table_info(SavedItems)")}
        sb = "i.season_backdrop_selected" if "season_backdrop_selected" in cols else "0"
        ad = "i.autodownload" if "autodownload" in cols else "0"
        rows = c.execute(f"select i.tmdb_id, i.library_title, i.poster_set_id, p.set_id, i.last_downloaded, {ad}, "
                         f"i.season_poster_selected, {sb}, i.titlecard_selected from SavedItems i join PosterSets p "
                         f"on p.id = i.poster_set_id where i.season_poster_selected or {sb} or i.titlecard_selected"
                         ).fetchall()
        q = c.execute("select value from Config where key like '%Mediux.DownloadQuality'").fetchone()
        optimized = (q[0] if q else "").strip('"') == "optimized"
    except Exception as e:
        c.close()
        log(f"checking AURA's saved sets for skipped images failed ({type(e).__name__}: {e})")
        return folders, []
    first = "skipped" not in state
    seen = state.setdefault("skipped", {})   # "lib|tmdb|set" -> {last, n (Plex episodes), ids (fetched), track}
    todo = []
    for tmdb, lib, psid, set_id, last, auto, sp, sbk, tc in rows:
        key = f"{lib}|{tmdb}|{set_id}"
        ent = seen.get(key) or {}
        changed = ent.get("last") != last
        if not changed and not (auto and ent.get("track")):
            continue
        t = aura_time(last)
        if t is None or now - t < 60:
            continue                                      # AURA is still downloading the set: next run
        if (first and now - t > SKIP_NEW_WINDOW) or s.library_dir(lib) is None:
            seen[key] = {"last": last}; continue
        kinds = [k for k, on in (("season_poster", sp), ("season_backdrop", sbk), ("titlecard", tc)) if on]
        todo.append((key, ent, changed, last, tmdb, lib, psid, kinds))
    out, eps = [], None
    for key, ent, changed, last, tmdb, lib, psid, kinds in todo:
        try:
            folders = folders or Folders(Plex(s))
            eps = eps or Episodes(s, folders.plex)
            its = [it for it in folders.items(lib, tmdb) if it.get("type") == "show"]
            if len(its) != 1:
                seen[key] = {"last": last}; continue      # not a show in Plex (or twice): nothing to fetch
            it = its[0]
            have = {(p["s"], p["e"]) for p in eps.plex_eps(it["ratingKey"])}
            if not changed and len(have) == ent.get("n"):
                continue                                  # Auto Download show, no new episodes in Plex
            if not changed:                               # Plex has new episodes: TMDb's list may be newer too
                try:
                    os.remove(os.path.join(s.data, "cache", f"tmdb-tv-{tmdb}.json"))
                except OSError:
                    pass
                eps.tmdb_cache.pop(str(tmdb), None)
            seasons = {a for a, b in have}
            imgs = c.execute("select image_id, image_type, image_season_number, image_episode_number, image_extension, "
                             "image_last_updated from ImageFiles where poster_set_id = ? and item_tmdb_id = ? and "
                             "image_type in (%s)" % ",".join("?" * len(kinds)), (psid, str(tmdb), *kinds)).fetchall()
            miss = [r for r in imgs if r[2] is not None and (
                (r[1] == "titlecard" and r[3] is not None and (r[2], r[3]) not in have) or
                (r[1] != "titlecard" and r[2] not in seasons))]
            done = set(ent.get("ids", [])) if not changed or ent.get("last") else set()
            got = []
            if miss:
                idt = eps.identity(it["ratingKey"], str(tmdb))
                for iid, typ, sn, en, ext, upd in miss:
                    sig = f"{iid}@{upd}"
                    if sig in done:
                        continue                          # fetched before and unchanged on MediUX
                    if typ == "titlecard":
                        if (sn, en) not in idt:
                            continue                      # not in Plex (yet): tried again when Plex adds episodes
                        name = f"S{sn:02d}E{en:02d}"
                    else:
                        if not any(a == sn for a, b in idt):
                            continue
                        name = f"Season{sn:02d}" + ("_background" if typ == "season_backdrop" else "")
                    url = (f"{MEDIUX_IMG}/jpg/{iid}.jpg" if optimized or not ext
                           else f"{MEDIUX_IMG}/original/{iid}.{ext.lstrip('.').lower()}")
                    got.append((name, url, sig))
            show = f"{lib}/{tmdb}"
            if got and dry_run:
                log(f"dry run: would fetch {len(got)} image(s) AURA skipped for {show} (Plex numbers them differently)")
            elif got:
                d = os.path.join(s.staging, lib, str(tmdb))
                os.makedirs(d, exist_ok=True)
                n = 0
                for name, url, sig in got:
                    dst = os.path.join(d, name + os.path.splitext(url)[1])
                    if not any(os.path.exists(os.path.join(d, name + e)) and not is_stub(os.path.join(d, name + e)) for e in IMG_EXT):
                        req = urllib.request.Request(url, headers={"User-Agent": f"aura-kometa-handoff/{VERSION}"})
                        with urllib.request.urlopen(req, timeout=60) as r:
                            data = r.read()
                        with open(dst + ".part", "wb") as f:
                            f.write(data)
                        os.replace(dst + ".part", dst)
                        os.utime(dst, (now - 120, now - 120))   # complete: no need to wait for the age check
                        n += 1
                    done.add(sig)
                if n:
                    log(f"fetched {n} image(s) AURA skipped for {show} (Plex numbers them differently)")
                    out.append((show, n))
            if not dry_run:
                seen[key] = {"last": last, "n": len(have), "ids": sorted(done), "track": bool(miss)}
        except SystemExit:
            raise
        except Exception as e:
            log(f"fetching skipped images for {lib}/{tmdb} failed ({type(e).__name__}: {e}); trying again next run")
    c.close()
    return folders, out


# ------------------------------------------------------------------------------------------ --fix-episodes
def fix_episodes(s, dry_run):
    """re-sort season/episode images already in Kometa's folders (copied by number by an older version) the way
    episodes.txt says; list the shows that are special cases without a line. Needs aura_db and a TMDb key."""
    if not s.aura_db:
        sys.exit("--fix-episodes needs [paths] aura_db (it reads which sets AURA saved)")
    if not s.tmdb_key():
        sys.exit("--fix-episodes needs a TMDb API key ([tmdb] apikey, HANDOFF_TMDB_APIKEY, or Kometa's tmdb apikey)")
    import sqlite3
    plex = Plex(s); folders = Folders(plex); eps = Episodes(s, plex); rules = load_episode_rules(s)
    prot = load_protected(s)
    lock = None
    for _ in range(120):                                  # the regular run moves assets and writes state.json too
        lock = take_lock(os.path.join(s.data, ".lock"))
        if lock is not None:
            break
        time.sleep(5)
    if lock is None:
        sys.exit("--fix-episodes: a hand-off run has been busy for 10 minutes; try again later")
    try:
        with open(s.state, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        rows = c.execute("select i.library_title, i.tmdb_id, max(i.last_downloaded) from SavedItems i where "
                         "i.titlecard_selected = 1 or i.season_poster_selected = 1 group by 1, 2").fetchall()
        cards_of, since = {}, {}
        for lib, tm, last in rows:
            since[(lib, tm)] = aura_time(last)
            for t, sn, en in c.execute("select f.image_type, f.image_season_number, f.image_episode_number from ImageFiles f "
                                       "join SavedItems i on i.poster_set_id = f.poster_set_id and i.tmdb_id = f.item_tmdb_id "
                                       "where i.tmdb_id = ? and i.library_title = ? and ((f.image_type = 'titlecard' and "
                                       "i.titlecard_selected = 1) or (f.image_type = 'season_poster' and "
                                       "i.season_poster_selected = 1))", (tm, lib)):
                if sn is None:
                    continue
                cards_of.setdefault((lib, tm), set()).add(("ep", sn, en) if t == "titlecard" else ("season", sn))
    finally:
        c.close()
    moved = specials = 0
    for (lib, tm), cs in sorted(cards_of.items()):
        libdir = s.library_dir(lib)
        if libdir is None or lib not in folders.sections_by_title():
            continue
        its = [it for it in folders.items(lib, tm) if it.get("type") == "show"]
        if not its:
            continue
        for it in its:
            for folder in folders.folder_names(it):
                try:
                    mp, info = episode_plan(s, eps, rules, lib, folder, tm, it, cs)
                except Exception as e:
                    log(f"{lib}/{folder}: episode matching failed ({type(e).__name__}: {e})"); continue
                if mp is None:
                    specials += 1
                    log(f"special case, no episodes.txt line: {lib}/{folder} ({'; '.join(info['reasons'])})")
                    for x, y in info["diffs"][:10]:
                        log(f"  by number {x}  |  by TMDb episode {y}")
                    continue
                moves = [(a, b) for a, b in mp.items() if b and a != b]
                if not moves or protected_by(prot, lib, folder) == f"{lib}/{folder}":
                    continue
                # where each image is now (copied by number) -> where it belongs; through temporary names, so
                # swaps and shifts don't overwrite each other
                plan, cutoff = [], since.get((lib, tm))
                done_at = (state.get("epmapped") or {}).get(f"{lib}|{tm}")
                if done_at and cutoff and done_at >= cutoff:
                    log(f"{lib}/{folder}: already placed by its episodes.txt line after AURA's last download; left as is")
                    continue
                for a, b in sorted(moves):
                    hit = protected_by(prot, lib, f"{folder}_{card_name(a)}") or protected_by(prot, lib, f"{folder}_{card_name(b)}")
                    if hit:
                        log(f"left {lib}/{folder}_{card_name(a)}: protected ({hit})")
                        continue
                    sdir, sstem = target(s, libdir, folder, card_name(a))
                    src = old_versions(sdir, sstem)
                    if not src:
                        continue
                    if cutoff and os.path.getmtime(src[0]) < cutoff - 600:
                        log(f"left {relpath(src[0], s.assets)}: older than AURA's download of the set, so not from it")
                        continue
                    plan.append((src[0], target(s, libdir, folder, card_name(b))))
                if not plan:
                    continue
                for src, (tdir, tstem) in plan:
                    log(f"{'would move' if dry_run else 'moving'} {relpath(src, s.assets)} -> "
                        f"{relpath(os.path.join(tdir, tstem + os.path.splitext(src)[1]), s.assets)}")
                if dry_run:
                    moved += len(plan); continue
                temps = []
                for i, (src, dst) in enumerate(plan):
                    tmp = os.path.join(os.path.dirname(src), f".aura-fix-{os.getpid()}-{i}{os.path.splitext(src)[1]}")
                    os.replace(src, tmp); temps.append((tmp, dst))
                _index.clear()
                sources = {os.path.splitext(os.path.basename(p_))[0] for p_, _ in plan}
                for tmp, (tdir, tstem) in temps:
                    for old in old_versions(tdir, tstem):
                        keep_old(s, lib, old)             # not one of the moved images: kept in replaced/
                    os.makedirs(tdir, exist_ok=True)
                    os.replace(tmp, os.path.join(tdir, tstem + os.path.splitext(tmp)[1]))
                    _index.clear(); moved += 1
                state.setdefault("epmapped", {})[f"{lib}|{tm}"] = time.time()
                for k in [k for k in state.get("skipped", {}) if k.startswith(f"{lib}|{tm}|")]:
                    state["skipped"].pop(k)               # the next run fetches the images AURA skipped (fetch_skipped)
    if moved and not dry_run:
        write_text(s.state + ".tmp", json.dumps(state, indent=1))
        os.replace(s.state + ".tmp", s.state)
    lock.close()
    log(f"--fix-episodes: {moved} image(s) {'would be ' if dry_run else ''}moved"
        + (f"; {specials} special case(s) without an episodes.txt line (listed above)" if specials else ""))
    return 0

# ------------------------------------------------------------------------------------------------ check
def aura_template_check(s):
    """[(ok?, text)] for AURA's save-locally name templates: does each file name come out as one the hand-off places?"""
    try:
        import sqlite3
        c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
        rows = c.execute("select key, value from Config where key like 'Images.SaveImagesLocally.NameTemplates.%'").fetchall()
        c.close()
    except Exception:
        return []
    out, bad = [], []
    vals = {"SeasonNumber": "01", "EpisodeNumber": "01", "TMDBID": "1", "Title": "x", "Year": "2000", "LibraryTitle": "x",
            "LibraryID": "1", "LibraryFolderName": "x", "FolderName": "x", "Edition": "", "EpisodeFileName": "x"}
    for k, v in rows:
        kind = k.rsplit(".", 1)[-1]
        try:
            t = json.loads(v)
        except ValueError:
            t = v
        if not t:
            continue
        name = re.sub(r"\{\{(\w+)\}\}", lambda m: vals.get(m.group(1), "x"), str(t)).rstrip("/").split("/")[-1]
        if kind.startswith("Collection"):
            good = bool(COLL_NAME.match(name))
        elif kind == "Titlecard" and "{{EpisodeFileName}}" in str(t):
            good = False
        else:
            n = norm_name(name)
            good = bool(NAME.match(n) or THUMB.match(n))
        if not good:
            bad.append(f"{kind} = {t}")
    if bad:
        out.append((False, "AURA name templates the hand-off can't read (see the README's AURA settings): " + "; ".join(bad)))
    elif rows:
        out.append((True, f"AURA name templates: all {len(rows)} give names the hand-off places"))
    return out


def check(s):
    ok = True
    def line(good, text):
        nonlocal ok
        ok = ok and good
        print(("  ok    " if good else "  FIX   ") + text)
    print(f"aura-kometa-handoff {VERSION_NAME}")
    print(f"settings: {s.file or 'none found, using the defaults'}")
    line(os.path.isdir(s.staging), f"AURA staging folder: {s.staging}")
    if os.path.isdir(s.assets):
        line(True, f"Kometa assets folder: {s.assets}")
        line(os.access(s.assets, os.W_OK), "assets folder is writable by this user" if os.access(s.assets, os.W_OK)
             else "assets folder isn't writable by this user (fix its owner, or run as the user that owns it)")
    else:
        line(False, f"Kometa assets folder {s.assets} doesn't exist: check [paths] assets (in Docker, mount Kometa's "
                    "config folder at /kometa), or create the folder if Kometa doesn't use assets yet")
    d = s.data if os.path.isdir(s.data) else os.path.dirname(os.path.abspath(s.data))
    line(os.access(d, os.W_OK), f"data folder (state, protected.txt, replaced/): {s.data}"
         + ("" if os.path.isdir(s.data) else " (made on the first run)"))
    print(f"  ..    layout: {s.layout} (Kometa asset_folders: {'true' if s.layout == 'folders' else 'false'})")
    folders = None
    try:
        plex = Plex(s)
        folders = Folders(plex)
        secs = folders.sections_by_title()
        line(True, f"Plex answers at {plex.url}: libraries {', '.join(sorted(secs)) or '(none)'}")
    except SystemExit as e:
        line(False, str(e)); secs = {}
    except Exception as e:
        line(False, f"Plex: {type(e).__name__}: {e}"); secs = {}
    staged = sorted(d for d in os.listdir(s.staging) if os.path.isdir(os.path.join(s.staging, d))) \
        if os.path.isdir(s.staging) else []
    for top in staged:
        n = sum(not is_stub(os.path.join(w, x)) for w, _, f in os.walk(os.path.join(s.staging, top)) for x in f)
        lib = folders.library_of(top, s) if folders and secs else (top if s.library_dir(top) else None)
        if top == COLL or not lib:
            print(f"  ..    '{top}' in staging isn't a handled Plex library or one of its root folders: only collection "
                  f"images in it are used ({n} files)")
            continue
        d = s.library_dir(lib)
        line(os.path.isdir(d), f"'{top}' = library '{lib}' -> {d}  ({n} files waiting in staging)")
    cd = s.collections_dir()
    line(os.path.isdir(cd), f"collection assets folder: {cd} (must be in Kometa's asset_directory list)"
         if os.path.isdir(cd) else f"collection assets folder {cd} doesn't exist (only needed once AURA saves "
         "collection images (AURA 1.1.0 or later); make it and add it to Kometa's asset_directory)")
    if s.aura_db:
        try:
            import sqlite3
            c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
            n = c.execute("select count(*) from SavedItems").fetchone()[0]; c.close()
            line(True, f"AURA database: {s.aura_db} ({n} saved items): leftovers are removed")
        except Exception as e:
            line(False, f"AURA database {s.aura_db}: {type(e).__name__}: {e}")
    else:
        print("  ..    leftovers: off (set [paths] aura_db to remove old images a new set doesn't cover)")
    if s.aura_db:
        print("  ..    leftovers in Plex: " + ("reset (Plex's own image is put back for each removed leftover)"
              if s.leftovers_in_plex == "reset" else "keep (Plex keeps showing a removed leftover)"))
    if s.aura_db:
        for good, text in aura_template_check(s):
            line(good, text)
    print(f"  ..    images it can't place: kept in staging {f'{s.hold_hours:g} h, then moved to replaced/' if s.hold_hours else 'until placed'}"
          " (hold_hours); collection images waiting for their collection: no limit")
    print("  ..    placeholders: " + ("on (needs AURA 1.4.4 or later, with Apply Images to Media Server off)" if s.placeholders else "off"))
    if s.aura_collections == "delete":
        line(bool(s.aura_db), "aura_collections = delete: Plex collections AURA creates are deleted"
             if s.aura_db else "aura_collections = delete needs [paths] aura_db")
    if not s.episode_matching:
        print("  ..    episode matching: off (episode_matching = off): season/episode images are copied by number")
    elif s.tmdb_key():
        try:
            tmdb_get(s, "/configuration")
            line(True, "episode matching: on (TMDb answers); special cases wait for episodes.txt")
        except Exception as e:
            line(False, f"episode matching: TMDb didn't answer ({type(e).__name__}: {e})")
    else:
        print("  ..    episode matching: off (no TMDb API key in [tmdb] apikey or Kometa's config): copied by number")
    if os.path.exists(s.episodes):
        r = load_episode_rules(s)
        print(f"  ..    episodes.txt: {sum(len(v) for v in r.values())} line(s) for {len(r)} show(s)")
    hook, where = s.discord_source()
    if s.webhook.lower() == "aura" and not s.aura_db:
        line(False, "discord_webhook = aura needs [paths] aura_db")
    print(f"  ..    Discord: {'posts to ' + hook[:45] + '… (from ' + where + ')' if hook else 'off (no webhook found or set)'}")
    print("all good: run it with --dry-run next" if ok else "fix the lines marked FIX, then run --check again")
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------- main
def interval_seconds():
    """INTERVAL / HANDOFF_INTERVAL: minutes, or with s/m/h (90s, 15m, 1h); default 15 minutes, at least 1 minute"""
    v = (os.environ.get("HANDOFF_INTERVAL") or os.environ.get("INTERVAL") or "15").strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([smh]?)", v)
    if not m:
        sys.exit(f"INTERVAL must be minutes or a number with s, m or h (90s, 15m, 1h), not {v!r}")
    return max(60.0, float(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "": 60}[m.group(2)])


def heartbeat(s):
    return os.path.join(s.data, ".last-run")


def health(s):
    """0 when the last finished run is younger than 2 intervals + 5 minutes (the Docker HEALTHCHECK)"""
    try:
        age = time.time() - os.path.getmtime(heartbeat(s))
    except OSError:
        print("no finished run yet"); return 1
    limit = 2 * interval_seconds() + 300
    print(f"last finished run {age / 60:.0f} min ago (limit {limit / 60:.0f} min)")
    return 0 if age <= limit else 1


def loop(a):
    every, stop = interval_seconds(), threading.Event()
    def bye(signum, frame):
        log(f"stopping ({signal.Signals(signum).name})"); stop.set()
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    log(f"aura-kometa-handoff {VERSION_NAME}: running every {every / 60:g} min" + (" (dry run)" if a.dry_run else ""))
    while not stop.is_set():
        try:
            run(a)
        except SystemExit as e:                           # a settings problem: say so and try again next time
            if e.code not in (None, 0):
                log(f"ERROR {e.code}")
        except Exception as e:
            log(f"ERROR {type(e).__name__}: {e}")
        stop.wait(every)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", help="settings file (default: HANDOFF_CONFIG, else aura-handoff.ini next to the script)")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    ap.add_argument("--check", action="store_true", help="test the settings, Plex and the folders")
    ap.add_argument("--loop", action="store_true", help="keep running, every INTERVAL (default 15 minutes)")
    ap.add_argument("--once", action="store_true", help="run once and exit (the default outside the Docker image)")
    ap.add_argument("--health", action="store_true", help="exit 0 if a run finished recently (for HEALTHCHECK)")
    ap.add_argument("--fix-episodes", action="store_true",
                    help="re-sort season/episode images already in Kometa's folders the way episodes.txt says")
    ap.add_argument("--reset-plex", nargs="+", metavar="IMAGE",
                    help="put Plex's own image back for these images (protected.txt names, e.g. "
                         "'TV Shows/Severance (2022)_Season01'); with --dry-run only shows what it would do")
    ap.add_argument("--version", action="version", version=VERSION_NAME)
    a = ap.parse_args()
    if a.reset_plex:
        sys.exit(reset_plex_command(Settings(a.config or default_config(), bool(a.config)), a.reset_plex, a.dry_run))
    if a.fix_episodes:
        sys.exit(fix_episodes(Settings(a.config or default_config(), bool(a.config)), a.dry_run))
    if a.check:
        sys.exit(check(Settings(a.config or default_config(), bool(a.config))))
    if a.health:
        sys.exit(health(Settings(a.config or default_config(), bool(a.config))))
    if a.loop and not a.once:
        return loop(a)
    run(a)


def run(a):
    s = Settings(a.config or default_config(), bool(a.config))   # read every run: edits apply without a restart
    os.makedirs(s.data, exist_ok=True)
    lock = take_lock(os.path.join(s.data, ".lock"))
    if lock is None:
        return                                            # the previous run is still busy
    _index.clear()                                        # --loop: see what changed in Kometa's folder since the last run
    if os.path.exists(s.state):
        with open(s.state, encoding="utf-8") as f:
            state = json.load(f)
    else:
        state = {}
    for k in ("done", "done_at", "protected"):
        state.setdefault(k, {})
    state.setdefault("reported", [])
    state.setdefault("waiting", {})   # rel -> time: collection images waiting for their collection to exist
    prot = load_protected(s)
    folders = None
    copied, replaced, unmatched, skipped, held, coll_wait = [], 0, [], [], [], []
    now = time.time()
    if not a.dry_run:                                     # waiting images gone from staging: forget them
        for rel in list(state["waiting"]):
            if not os.path.isfile(os.path.join(s.staging, rel)):
                state["waiting"].pop(rel)
    aura_removed = []
    if s.aura_collections == "delete" and s.aura_db:
        try:
            folders = Folders(Plex(s))
            aura_removed = remove_aura_collections(s, folders.plex, prot, a.dry_run)
        except Exception as e:
            log(f"removing AURA's collections failed ({type(e).__name__}: {e})")

    try:
        folders, fetched = fetch_skipped(s, state, folders, a.dry_run, now)
    except Exception as e:
        log(f"fetching skipped images failed ({type(e).__name__}: {e})"); fetched = []

    def is_coll_file(f):
        b = os.path.splitext(f)[0]
        return bool(COLL_FILE.match(b) or COLL_SKIP.match(b))

    # (library, staging dir, key, rel dir, collection folder?, library the collection belongs to)
    work, seen = [], set()
    for top in sorted(os.listdir(s.staging)) if os.path.isdir(s.staging) else []:
        td = os.path.join(s.staging, top)
        if top.startswith(".") or not os.path.isdir(td):
            continue
        if top == COLL:                                   # <staging>/Collections/<key>/
            for k in sorted(os.listdir(td)):
                work.append((COLL, os.path.join(td, k), k, f"{COLL}/{k}", True, None)); seen.add(os.path.join(td, k))
            continue
        if any(is_coll_file(f) for f in os.listdir(td)):
            continue                                      # <staging>/<Collection name>/: found by the walk below
        try:
            folders = folders or Folders(Plex(s))
            lib = folders.library_of(top, s)
        except SystemExit:
            raise
        except Exception as e:
            log(f"couldn't read Plex's libraries ({type(e).__name__}: {e})"); lib = None
        if not lib:
            continue                                      # not a library: only its collection folders are used
        for sub in sorted(os.listdir(td)):
            sd = os.path.join(td, sub)
            if not os.path.isdir(sd):
                continue
            if sub == COLL:                               # <library folder>/Collections/<key>/
                for k in sorted(os.listdir(sd)):
                    work.append((COLL, os.path.join(sd, k), k, f"{top}/{COLL}/{k}", True, lib)); seen.add(os.path.join(sd, k))
            elif any(is_coll_file(f) for f in os.listdir(sd)) and not sub.isdigit():
                work.append((COLL, sd, sub, f"{top}/{sub}", True, lib)); seen.add(sd)   # <library folder>/<Collection>/
            else:
                work.append((lib, sd, sub, f"{top}/{sub}", False, lib)); seen.add(sd)   # <library folder>/<TMDb ID>/
    strays = []                                           # images in no library item or collection folder
    for root, dirs, files in os.walk(s.staging) if os.path.isdir(s.staging) else []:
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        if root in seen:
            continue
        if root != s.staging and any(is_coll_file(f) for f in files):   # any other folder with collection-* images
            work.append((COLL, root, os.path.basename(root), relpath(root, s.staging), True, None)); seen.add(root)
            continue
        for f in sorted(files):
            rel = relpath(os.path.join(root, f), s.staging)
            if os.path.splitext(f)[1].lower() not in IMG_EXT or rel in state["reported"]:
                continue
            try:
                if now - os.path.getmtime(os.path.join(root, f)) < 60:
                    continue                              # AURA may still be writing it
            except OSError:
                continue
            if not is_stub(os.path.join(root, f)):
                strays.append(rel)

    items = []          # every staged file, NEWEST first: when two go to the same asset in one run (AURA saved the
    for lib, d, tmdb, reld, is_coll, clib in work:        # same collection under two library folders), the newest wins
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            if is_stub(os.path.join(d, fn)):
                continue
            try:
                items.append((-os.path.getmtime(os.path.join(d, fn)), reld, fn, lib, d, tmdb, is_coll, clib))
            except OSError:
                continue
    # season and episode images: per show, where each one goes (episode matching, episodes.txt) or wait (special case)
    rules = load_episode_rules(s)
    eps = None
    if s.episode_matching and s.tmdb_key():
        try:
            folders = folders or Folders(Plex(s))
            eps = Episodes(s, folders.plex)
        except SystemExit:
            raise
        except Exception as e:
            log(f"episode matching off this run ({type(e).__name__}: {e})")
    groups = {}                                           # staging dir -> (library, key, {card: staged name})
    for _, reld, fn, lib, d, key, is_coll, clib in items:
        nm = norm_name(os.path.splitext(fn)[0])
        c = card(nm)
        if not is_coll and c and os.path.splitext(fn)[1].lower() in IMG_EXT:
            groups.setdefault(d, (lib, key, reld, {}))[3][c] = nm
    plans = {}                                            # staging dir -> {card: target} or None (waiting)
    special = []                                          # (show, info, rel dir, signature) to post
    epmaps = {}                                           # (library, TMDb ID) -> {plan key: plan key or None}
    for d, (lib, key, reld, cs) in groups.items():
        try:
            folders = folders or Folders(Plex(s))
            names, tm, it, how = folders.resolve(lib, key)
        except SystemExit:
            raise
        except Exception as e:
            log(f"couldn't look up {reld} in Plex ({type(e).__name__}: {e})"); continue
        if not names:
            continue                                      # reported as not found by the main loop
        try:
            mp, info = episode_plan(s, eps, rules, lib, names[0], tm, it, set(cs))
        except Exception as e:
            log(f"episode matching for {reld} failed ({type(e).__name__}: {e}); copying by number")
            mp, info = {c: c for c in cs}, None
        plans[d] = mp
        if mp is None:
            sig = ",".join(sorted(card_name(c) for c in cs)) + "|" + ",".join(x[0] for x in info["sets"])
            show = f"{lib}/{names[0]}"
            if state.setdefault("special", {}).get(show) != sig:
                special.append((show, info, reld, sig))
        elif any(v != c for c, v in mp.items()) and tm:
            epmaps[(lib, tm)] = {plan_key(c): (plan_key(v) if v else None) for c, v in mp.items()}
            if not a.dry_run:
                state.setdefault("epmapped", {})[f"{lib}|{tm}"] = time.time()
            for c, v in sorted(mp.items()):
                if v != c:
                    log(f"{lib}/{names[0]}: {card_name(c)} -> {card_name(v) if v else 'not used'} (episodes.txt)")
    waiting_eps = []                                      # staged files of special cases, waiting for episodes.txt

    taken = {}          # (asset dir, stem) -> staged file that set it this run
    colls = None
    why = {}       # unmatched collection image -> reason
    touched = {}   # (library, TMDb ID) -> (folder names, staging dir, rel dir): items handed off this run
    handled = set()
    for _, reld, fn, lib, d, tmdb, is_coll, clib in sorted(items):
                src = os.path.join(d, fn)
                name, ext = os.path.splitext(fn)
                rel = f"{reld}/{fn}"
                if ext.lower() not in IMG_EXT or not os.path.isfile(src):
                    continue
                if now - os.path.getmtime(src) < 60:
                    continue                              # AURA may still be writing it
                st = os.stat(src)
                sig = [int(st.st_mtime), st.st_size]
                if state["done"].get(rel) == sig:
                    continue
                if COLL_SKIP.match(name):                         # not used by Kometa: just let it age out
                    if not a.dry_run:
                        state["done"][rel] = sig
                        state["done_at"].setdefault(rel, time.time())
                    continue
                res_tmdb = None
                coll_img = is_coll or bool(COLL_FILE.match(name))
                if coll_img:
                    if not COLL_NAME.match(name):
                        if rel not in state["reported"]:
                            skipped.append(rel)
                        continue
                    folders = folders or Folders(Plex(s))
                    colls = colls or Collections(s, folders)
                    cname, how = colls.get(tmdb, clib)
                    if not cname and how.startswith(NO_COLL):     # collection doesn't exist yet: wait, no time limit
                        if rel in state["reported"] and not a.dry_run:   # reported by an older version: switch over
                            state["reported"].remove(rel)
                            state.setdefault("reported_at", {}).pop(rel, None)
                            state["waiting"][rel] = time.time()
                        if rel not in state["waiting"]:
                            coll_wait.append(rel); why[rel] = how
                        continue
                    if not cname:
                        if rel not in state["reported"]:
                            unmatched.append(rel); why[rel] = how
                        continue
                    kind = COLL_NAME.match(name).group(2)
                    names, name, libdir, plib = [cname], {"backdrop": "background"}.get(kind, kind), \
                        s.collections_dir(), COLL
                else:
                    if THUMB.match(name):                         # Kometa has no thumb asset: let it age out
                        if not a.dry_run:
                            state["done"][rel] = sig
                            state["done_at"].setdefault(rel, time.time())
                            if s.placeholders:
                                note_stub(state, reld, lib, tmdb, [], name, "")
                        log(f"{'would leave' if a.dry_run else 'left'} {rel} in staging: Kometa has no thumb asset")
                        continue
                    name = norm_name(name)
                    if not NAME.match(name):
                        if rel not in state["reported"]:
                            skipped.append(rel)
                        continue
                    folders = folders or Folders(Plex(s))
                    names, res_tmdb, _, res_how = folders.resolve(lib, tmdb)
                    if not names:
                        if rel not in state["reported"]:
                            unmatched.append(rel); why[rel] = res_how
                        continue
                    c = card(name)
                    if c and d in plans:
                        if plans[d] is None:                  # special case: waits for episodes.txt
                            waiting_eps.append(rel); continue
                        tgt = plans[d].get(c, c)
                        if tgt is None:                       # episodes.txt: not used
                            if not a.dry_run:
                                state["done"][rel] = sig
                                state["done_at"][rel] = time.time()
                                if s.placeholders:
                                    note_stub(state, reld, lib, tmdb, names, os.path.splitext(fn)[0], "")
                            log(f"{'would skip' if a.dry_run else 'skipped'} {rel} (episodes.txt: not used)")
                            continue
                        name = card_name(tgt)
                    libdir, plib, how = s.library_dir(lib), lib, ""
                ext = ".jpg" if ext.lower() == ".jpeg" else ext.lower()
                holding = False
                for folder in names:
                    key = asset_key(folder, name)
                    tdir, stem = target(s, libdir, folder, name)
                    dst = os.path.join(tdir, stem + ext)
                    show = relpath(dst, s.assets)
                    olds = old_versions(tdir, stem)
                    if (tdir, stem) in taken:             # a newer staged image already set it this run
                        log(f"{'would skip' if a.dry_run else 'skipped'} {rel}: {show} comes from the newer {taken[(tdir, stem)]}")
                        continue
                    p = protected_by(prot, plib, key)
                    if p and olds:                        # protected and something is there: leave it
                        if not (os.path.exists(dst) and same_file(src, dst)):
                            holding = True
                            if state["protected"].get(rel) != sig:
                                held.append((rel, show, p))
                        continue
                    taken[(tdir, stem)] = rel
                    if os.path.exists(dst) and same_file(src, dst):
                        olds = [o for o in olds if o != dst]     # already there: only clear other formats
                        if not olds:
                            continue
                        if a.dry_run:
                            log(f"would move {len(olds)} other format(s) of {show} aside"); continue
                        for old in olds:
                            keep_old(s, plib, old); replaced += 1
                        _index[tdir][stem] = [os.path.basename(dst)]
                        log(f"{show} already current; moved {len(olds)} other format(s) aside")
                        continue
                    if a.dry_run:
                        log(f"would copy {rel} -> {show}" + (f" (replacing {len(olds)})" if olds else "")); continue
                    os.makedirs(tdir, exist_ok=True)
                    for old in olds:
                        keep_old(s, plib, old); replaced += 1
                    tmp = os.path.join(tdir, f".aura-{os.getpid()}{ext}")
                    shutil.copyfile(src, tmp)
                    os.replace(tmp, dst)
                    _index.setdefault(tdir, {})[stem] = [os.path.basename(dst)]
                    copied.append(show)
                    log(f"copied {rel} -> {show}" + (f" (replaced {len(olds)})" if olds else "")
                        + (" [new collection asset name: check it is the collection's name in Kometa]" if how == "new" else ""))
                if not coll_img and not holding and res_tmdb:
                    touched[(lib, res_tmdb)] = (names, d, reld); handled.add(rel)
                if a.dry_run:
                    continue
                if holding:                               # retried every run; applied once unprotected
                    state["protected"][rel] = sig
                else:
                    state["done"][rel] = sig
                    state["done_at"][rel] = time.time()
                    if s.placeholders and not coll_img:
                        note_stub(state, reld, lib, tmdb, names, os.path.splitext(fn)[0], name)
                    state["protected"].pop(rel, None)
                    if rel in state["reported"]:
                        state["reported"].remove(rel)
                    state.setdefault("reported_at", {}).pop(rel, None)
                    if state["waiting"].pop(rel, None):
                        log(f"{rel}: its collection exists now, handed off")

    expired = expire_reported(s, state, a.dry_run)   # after the loop: images placed this run are spared
    removed_left = []
    cleaned = remove_leftovers(s, state, prot, touched, handled, a.dry_run, epmaps, removed_left, rules) if s.aura_db and touched else 0
    plex_need = []
    if s.leftovers_in_plex == "reset" and (removed_left or state.get("plex_reset")):
        try:
            folders = folders or Folders(Plex(s))
            plex_need = reset_leftovers(s, state, folders, removed_left, a.dry_run, now)
        except Exception as e:
            log(f"Plex: resetting leftovers failed ({type(e).__name__}: {e}); tried again next run")
    for show, info, reld, sig in special:
        log(f"special case, waiting for episodes.txt: {show} ({'; '.join(info['reasons'])})")
        for x, y in info["diffs"][:40]:
            log(f"  {show}: by number {x}  |  by TMDb episode {y}")
    if a.dry_run:
        for r, t, p in held:
            log(f"protected ({p}), would leave {t} as is")
        for r in unmatched:
            log(f"not matched: {r} ({why.get(r, 'TMDb ID not in Plex')})")
        for r in skipped:
            log(f"unexpected name: {r}")
        for r in strays:
            log(f"in no library or collection folder, would report: {r}")
        for r in coll_wait:
            log(f"would wait for its collection: {r} ({why[r]})")
        for r in state["waiting"]:
            log(f"still waiting for its collection: {r}")
        if waiting_eps:
            log(f"{len(waiting_eps)} season/episode image(s) of special cases wait in staging for episodes.txt")
        log("dry run: nothing changed")
        write_text(heartbeat(s), f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} (dry run)\n")
        return
    hold_text = f"{s.hold_hours:g} h" if s.hold_hours else "until placed"
    if copied or cleaned:
        log(f"{len(copied)} copied, {replaced} replaced" + (f", {cleaned} leftover(s) removed" if s.aura_db else ""))
    if plex_need:
        lines = [f"🖼️ **AURA hand-off:** {len(plex_need)} removed leftover(s) still show in Plex"]
        lines += [f"- `{t}`: {why}" for t, why in plex_need[:20]]
        lines.append("Pick another image in Plex (Edit → Poster/Background), or add an asset to Kometa's folder.")
        post(s, "\n".join(lines))
    if held:
        lines = [f"🔒 **AURA hand-off:** {len(held)} image(s) not applied because the item is protected"]
        lines += [f"- `{t}` (protected by `{p}`)" for r, t, p in held[:20]]
        if len(held) > 20:
            lines.append(f"- … {len(held) - 20} more in the hand-off's log")
        lines.append("Your file stays in Kometa's folder. To use AURA's, remove the line from protected.txt.")
        for r, t, p in held:
            log(f"protected ({p}): left {t} as is")
        post(s, "\n".join(lines))
    if unmatched or skipped:
        lines = [f"⚠️ **AURA hand-off:** {len(unmatched) + len(skipped)} image(s) couldn't go to Kometa's asset folders"]
        lines += [f"- not matched: `{r}` ({why.get(r, 'TMDb ID not in Plex')})" for r in unmatched[:15]]
        lines += [f"- unexpected file name (check AURA's name templates): `{r}`" for r in skipped[:15]]
        if len(unmatched) > 15 or len(skipped) > 15:
            lines.append("- … more in the hand-off's log")
        lines.append(f"They stay in AURA's staging folder and are retried every run ({hold_text}); posted once per file.")
        for r in unmatched + skipped:
            log(f"couldn't hand off: {r}" + (f" ({why[r]})" if r in why else ""))
        if post(s, "\n".join(lines)):
            state["reported"] += unmatched + skipped
            for r in unmatched + skipped:
                state.setdefault("reported_at", {})[r] = time.time()
    if strays:
        lines = [f"⚠️ **AURA hand-off:** {len(strays)} image(s) are in no library or collection folder in AURA's staging"]
        lines += [f"- `{r}`" for r in strays[:15]]
        if len(strays) > 15:
            lines.append(f"- … {len(strays) - 15} more in the hand-off's log")
        lines.append("A top folder must be a Plex library or one of its root folders; collections need collection-* "
                     f"images. Kept in staging ({hold_text}); posted once per file.")
        for r in strays:
            log(f"in no library or collection folder: {r}")
        if post(s, "\n".join(lines)):
            state["reported"] += strays
            for r in strays:
                state.setdefault("reported_at", {})[r] = time.time()
    if coll_wait:
        lines = [f"⏳ **AURA hand-off:** {len(coll_wait)} collection image(s) are waiting for their collection to exist"]
        lines += [f"- `{r}`" for r in coll_wait[:15]]
        if len(coll_wait) > 15:
            lines.append(f"- … {len(coll_wait) - 15} more in the hand-off's log")
        lines.append("No Kometa collection asset or Plex collection has that name yet. They stay in staging (no time "
                     "limit) and go in on the first run after the collection exists. Posted once.")
        for r in coll_wait:
            log(f"waiting for its collection: {r} ({why[r]})")
        if post(s, "\n".join(lines)):
            for r in coll_wait:
                state["waiting"][r] = time.time()
    for show, info, reld, sig in special:
        lines = [f"🧩 **AURA hand-off:** `{show}` is a special case: its season/episode images wait in staging"]
        lines += [f"- {r}" for r in info["reasons"]]
        for sid, title, creator, kinds in info["sets"][:3]:
            lines.append(f"- set: {title} by {creator} (MediUX set {sid}; {kinds.strip()})")
        if info["diffs"]:
            lines.append("By number → by TMDb episode:")
            lines += [f"`{x}` → `{y}`" for x, y in info["diffs"][:12]]
            if len(info["diffs"]) > 12:
                lines.append(f"… {len(info['diffs']) - 12} more in the hand-off's log")
        lines.append(f"Say how they go with one line in episodes.txt (in the hand-off's data folder), e.g. "
                     f"`{show}: number` (as numbered), `{show}: tmdb` (by TMDb episode) or "
                     f"`{show}: number; S00E01-S00E03 = S01E12-S01E14`. Posted once.")
        if post(s, "\n".join(lines)):
            state.setdefault("special", {})[show] = sig
    if aura_removed:
        lines = [f"🧹 **AURA hand-off:** deleted {len(aura_removed)} Plex collection(s) AURA created (aura_collections = delete)"]
        lines += [f"- `{t}` ({n} item(s))" for t, n in aura_removed[:15]]
        if len(aura_removed) > 15:
            lines.append(f"- … {len(aura_removed) - 15} more in the hand-off's log")
        lines.append("Their images go to Kometa's collection of the same name, or wait until it exists. "
                     "The items' Collection field was left unlocked.")
        post(s, "\n".join(lines))
    if expired:
        lines = [f"🗑️ **AURA hand-off:** {len(expired)} reported image(s) weren't placed within {hold_text} and were moved out of staging"]
        lines += [f"- `{r}`" for r in expired[:15]]
        if len(expired) > 15:
            lines.append(f"- … {len(expired) - 15} more in the hand-off's log")
        lines.append(f"Kept {s.keep_days} days in replaced/<date>/Unplaced.")
        post(s, "\n".join(lines))
    prune_replaced(s)
    def is_library(name):
        try:
            return (folders or Folders(Plex(s))).library_of(name, s) is not None
        except Exception:
            return True                                   # can't tell: keep the folder
    clean_staging(s, state, is_library)
    try:
        if s.placeholders:
            if "stubs_at" not in state and s.aura_db:
                folders = fill_stubs(s, state, folders)
            folders = check_stubs(s, state, folders, now)
        elif "stubs" in state:
            drop_stubs(s, state)
    except Exception as e:                                # never in the way of the hand-off itself
        log(f"placeholders failed ({type(e).__name__}: {e}); tried again next run")
    if not a.loop:                                        # a single run says how it went, never silent (1.8.4)
        missing = []
        if not os.path.isdir(s.assets):
            missing.append(f"the Kometa assets folder {s.assets} doesn't exist")
        if not ((s.plex_url or s.kometa_value("plex", "url")) and (s.plex_token or s.kometa_value("plex", "token"))):
            missing.append("no Plex url/token")
        if missing:
            log("not set up yet: " + "; ".join(missing) + ". Run --check to see what to fix.")
        elif not items and not fetched and not aura_removed:
            log("done: nothing new in AURA's staging folder")
    tmp = s.state + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, s.state)
    write_text(heartbeat(s), f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        log(f"ERROR {type(e).__name__}: {e}")
        sys.exit(1)
