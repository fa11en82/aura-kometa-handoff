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
import argparse, configparser, datetime, json, os, pathlib, re, shutil, signal, sys, threading, time, urllib.request
try:
    import fcntl                                          # Linux, macOS
except ImportError:                                       # Windows
    fcntl = None
    import msvcrt

VERSION = "1.6.0"
HERE = os.path.dirname(os.path.realpath(__file__))
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".jfif")   # compared lower-case, so .JPG counts too
NAME = re.compile(r"^(poster|background|Season\d{2,}|S\d{2,}E\d{2,})$")
COLL = "Collections"   # staging folder name for collections, and how protected.txt / messages name them
COLL_NAME = re.compile(r"^(collection-poster|collection-backdrop|collection-background|poster|background|backdrop)$")
COLL_FILE = re.compile(r"^collection-(poster|backdrop|background)$")   # marks a collection image anywhere
COLL_SKIP = re.compile(r"^collection-square$")                          # AURA saves it; Kometa doesn't use it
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
    """environment variable for a setting: HANDOFF_<KEY>, HANDOFF_PLEX_<KEY> for [plex]"""
    return f"HANDOFF_{'PLEX_' if section == 'plex' else ''}{key.upper()}"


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
        ids, sec = {}, self.sections_by_title().get(lib)
        if sec:
            for it in self.plex.get(f"/library/sections/{sec['key']}/all?includeGuids=1").get("Metadata", []):
                for g in it.get("Guid", []):
                    if g["id"].startswith("tmdb://"):
                        ids.setdefault(g["id"][7:], []).append(it)
        self.ids[lib] = ids

    def get(self, lib, tmdb):
        """folder names (several if the same movie is in the library twice, e.g. two editions)"""
        key = (lib, tmdb)
        if key in self.cache:
            return self.cache[key]
        self._load(lib)
        out = []
        for it in self.ids[lib].get(tmdb, []):
            if it["type"] == "movie":
                for media in it.get("Media", []):
                    for part in media.get("Part", []):
                        out.append(part["file"].replace("\\", "/").split("/")[-2])
            else:
                for loc in self.plex.get(f"/library/metadata/{it['ratingKey']}")["Metadata"][0].get("Location", []):
                    out.append(loc["path"].replace("\\", "/").rstrip("/").split("/")[-1])
        self.cache[key] = out = sorted(set(out))
        return out


NO_COLL = "no Kometa collection asset or Plex collection named "   # such images wait for their collection


def loose(t):
    return re.sub(r"[^0-9a-z]", "", t.casefold())


def kometa_name(title):
    """the file name Kometa uses for a collection asset: characters not allowed in file names removed"""
    return re.sub(r"\s{2,}", " ", re.sub(r'[\\/:*?"<>|]', "", title)).strip().rstrip(".")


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


def clean_staging(s, state, is_library=lambda name: True):
    """delete staging files handed off more than staging_days ago (0 = this run) and unchanged since"""
    if s.staging_days is None:
        return
    cutoff, n = time.time() - s.staging_days * 86400, 0
    for rel, at in list(state["done_at"].items()):
        if at > cutoff:
            continue
        src = os.path.join(s.staging, rel)
        try:
            st = os.stat(src)
            if [int(st.st_mtime), st.st_size] != state["done"].get(rel):
                continue                                   # AURA saved a newer version: handled normally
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
        log(f"staging: deleted {n} handed-off file(s)" if not s.staging_days
            else f"staging: deleted {n} file(s) handed off more than {s.staging_days} days ago")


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
              "season_poster": "season_poster_selected", "titlecard": "titlecard_selected"}


def image_kind(name):
    """(AURA image type, key) for a Kometa image name (poster, background, Season01, S01E02), else None"""
    if name == "poster": return ("poster", "poster")
    if name == "background": return ("backdrop", "backdrop")
    m = re.fullmatch(r"Season(\d+)", name)
    if m: return ("season_poster", f"S{int(m.group(1))}")
    m = re.fullmatch(r"S(\d+)E(\d+)", name)
    if m: return ("titlecard", f"S{int(m.group(1))}E{int(m.group(2))}")
    return None


def aura_plan(s, lib, tmdb):
    """per image type: the keys the saved set(s) give, "keep" or "remove"; None when AURA has no saved set.
    AURA.db: SavedItems = which set each image type of an item was saved from, ImageFiles = what a set holds."""
    import sqlite3
    c = sqlite3.connect(db_uri(s.aura_db), uri=True, timeout=10)
    try:
        rows = c.execute("select poster_set_id, " + ", ".join(LEFT_TYPES.values()) +
                         " from SavedItems where tmdb_id = ? and library_title = ?", (str(tmdb), lib)).fetchall()
        if not rows:
            return None
        have = {}                                         # set id -> {type: keys}
        for sid in {r[0] for r in rows}:
            d = have.setdefault(sid, {})
            for t, sn, en in c.execute("select image_type, image_season_number, image_episode_number from ImageFiles "
                                       "where poster_set_id = ? and item_tmdb_id = ?", (sid, str(tmdb))):
                if t in ("poster", "backdrop"): key = t
                elif t == "season_poster" and sn is not None: key = f"S{sn}"
                elif t == "titlecard" and sn is not None and en is not None: key = f"S{sn}E{en}"
                else: continue
                d.setdefault(t, set()).add(key)
    finally:
        c.close()
    plan = {}
    for i, t in enumerate(LEFT_TYPES):
        chosen = [r[0] for r in rows if r[1 + i]]
        if chosen:                                        # this type came from a set: only what the set has
            plan[t] = set().union(*(have[sid].get(t, set()) for sid in chosen))
        elif any(have[sid].get(t) for sid in have):
            plan[t] = "keep"                              # a set has it, but it was left out on purpose
        else:
            plan[t] = "remove"                            # no saved set covers it
    return plan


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


def remove_leftovers(s, state, prot, touched, handled, dry_run):
    """after an item's new images are in, move its Kometa images the saved AURA set(s) don't cover to replaced/"""
    n = 0
    for (lib, tmdb), (names, d, reld) in sorted(touched.items()):
        waiting = False                                   # more of this item still to come: clean up later
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            if os.path.splitext(fn)[1].lower() not in IMG_EXT:
                continue
            r, st = f"{reld}/{fn}", os.stat(os.path.join(d, fn))
            if r not in handled and state["done"].get(r) != [int(st.st_mtime), st.st_size]:
                waiting = True
        if waiting:
            continue
        try:
            plan = aura_plan(s, lib, tmdb)
        except Exception as e:
            log(f"leftovers: couldn't read AURA's database ({type(e).__name__}: {e})")
            return n
        if not plan:
            continue
        libdir = s.library_dir(lib)
        for folder in names:
            if f"{lib}/{folder}" in prot:
                continue                                  # whole item protected
            tdir, imgs = item_images(s, libdir, folder)
            missing = [k for t, r in plan.items() if isinstance(r, set) for k in r if (t, k) not in imgs]
            left = [x for (t, k), xs in imgs.items() for x in xs
                    if plan.get(t) == "remove" or (isinstance(plan.get(t), set) and k not in plan[t])]
            if not left:
                continue
            if missing:
                log(f"leftovers: {lib}/{folder} left as is, {len(missing)} image(s) of the saved set aren't there yet")
                continue
            for path, stem, name in left:
                show = relpath(path, s.assets)
                if protected_by(prot, lib, asset_key(folder, name)):
                    continue
                if dry_run:
                    log(f"would remove leftover {show} (not in AURA's saved set)"); continue
                keep_old(s, lib, path); n += 1
                _index[tdir][stem] = [x for x in _index[tdir][stem] if x != os.path.basename(path)]
                if not _index[tdir][stem]:
                    del _index[tdir][stem]
                log(f"removed leftover {show} (not in AURA's saved set; kept in replaced/ {s.keep_days} days)")
    return n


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


# ------------------------------------------------------------------------------------------------ check
def check(s):
    ok = True
    def line(good, text):
        nonlocal ok
        ok = ok and good
        print(("  ok    " if good else "  FIX   ") + text)
    print(f"aura-kometa-handoff {VERSION}")
    print(f"settings: {s.file or 'none found, using the defaults'}")
    line(os.path.isdir(s.staging), f"AURA staging folder: {s.staging}")
    line(os.path.isdir(s.assets), f"Kometa assets folder: {s.assets}")
    line(os.access(s.assets, os.W_OK), "assets folder is writable by this user" if os.access(s.assets, os.W_OK)
         else "assets folder isn't writable by this user")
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
        n = sum(len(f) for _, _, f in os.walk(os.path.join(s.staging, top)))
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
    print(f"  ..    images it can't place: kept in staging {f'{s.hold_hours:g} h, then moved to replaced/' if s.hold_hours else 'until placed'}"
          " (hold_hours); collection images waiting for their collection: no limit")
    if s.aura_collections == "delete":
        line(bool(s.aura_db), "aura_collections = delete: Plex collections AURA creates are deleted"
             if s.aura_db else "aura_collections = delete needs [paths] aura_db")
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
    log(f"aura-kometa-handoff {VERSION}: running every {every / 60:g} min" + (" (dry run)" if a.dry_run else ""))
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
    ap.add_argument("--version", action="version", version=VERSION)
    a = ap.parse_args()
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
            strays.append(rel)

    items = []          # every staged file, NEWEST first: when two go to the same asset in one run (AURA saved the
    for lib, d, tmdb, reld, is_coll, clib in work:        # same collection under two library folders), the newest wins
        for fn in os.listdir(d) if os.path.isdir(d) else []:
            try:
                items.append((-os.path.getmtime(os.path.join(d, fn)), reld, fn, lib, d, tmdb, is_coll, clib))
            except OSError:
                continue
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
                    names, name, libdir, plib = [cname], ("poster" if name.endswith("poster") else "background"), \
                        s.collections_dir(), COLL
                else:
                    if not tmdb.isdigit() or not NAME.match(name):
                        if rel not in state["reported"]:
                            skipped.append(rel)
                        continue
                    folders = folders or Folders(Plex(s))
                    names = folders.get(lib, tmdb)
                    if not names:
                        if rel not in state["reported"]:
                            unmatched.append(rel)
                        continue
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
                if not coll_img and not holding:
                    touched[(lib, tmdb)] = (names, d, reld); handled.add(rel)
                if a.dry_run:
                    continue
                if holding:                               # retried every run; applied once unprotected
                    state["protected"][rel] = sig
                else:
                    state["done"][rel] = sig
                    state["done_at"][rel] = time.time()
                    state["protected"].pop(rel, None)
                    if rel in state["reported"]:
                        state["reported"].remove(rel)
                    state.setdefault("reported_at", {}).pop(rel, None)
                    if state["waiting"].pop(rel, None):
                        log(f"{rel}: its collection exists now, handed off")

    expired = expire_reported(s, state, a.dry_run)   # after the loop: images placed this run are spared
    cleaned = remove_leftovers(s, state, prot, touched, handled, a.dry_run) if s.aura_db and touched else 0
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
        log("dry run: nothing changed")
        write_text(heartbeat(s), f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} (dry run)\n")
        return
    hold_text = f"{s.hold_hours:g} h" if s.hold_hours else "until placed"
    if copied or cleaned:
        log(f"{len(copied)} copied, {replaced} replaced" + (f", {cleaned} leftover(s) removed" if s.aura_db else ""))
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
        lines += [f"- collection not matched: `{r}` ({why[r]})" if r in why else f"- not found in Plex by TMDb ID: `{r}`"
                  for r in unmatched[:15]]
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
