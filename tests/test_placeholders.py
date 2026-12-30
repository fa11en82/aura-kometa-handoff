"""Placeholders: a handed-off image leaves AURA's end line in staging, and it follows Kometa's folder (fake Plex)."""
import argparse, importlib.util, json, os, sqlite3, tempfile, time
sp = importlib.util.spec_from_file_location("h", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aura-kometa-handoff.py")); h = importlib.util.module_from_spec(sp); sp.loader.exec_module(h)
TAG = b"\naura:20261230T071412.123456789Z:93df285c9ece"
LIB, ID = "TV Shows", "226637"
NAMES = {ID: ["Show (2024)"], "7": ["Old (1999)"]}


class F:
    def __init__(self, plex): self.plex = plex
    def library_of(self, top, s): return top if top == LIB else None
    def resolve(self, lib, key):
        n = NAMES.get(key)
        return (list(n), key, {"ratingKey": "1"}, "TMDb ID") if n else ([], None, None, "TMDb ID not in Plex")


h.Folders, h.Plex = F, lambda s: None


def put(path, data, age=300):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, (time.time() - age,) * 2)


with tempfile.TemporaryDirectory() as t:
    db = os.path.join(t, "AURA.db"); c = sqlite3.connect(db); cols = list(h.LEFT_TYPES.values())
    c.execute(f"create table SavedItems (tmdb_id, library_title, poster_set_id, {', '.join(cols)})")
    c.execute("create table ImageFiles (poster_set_id, item_tmdb_id, image_type, image_season_number, image_episode_number)")
    c.execute("create table Config (key, value)")
    d, sn = "/{{LibraryTitle}}/{{TMDBID}}/", "{{SeasonNumber}}"
    for k, v in {"Poster": "poster", "Backdrop": "background", "SeasonPoster": "Season" + sn, "Titlecard": "S" + sn + "E{{EpisodeNumber}}"}.items():
        c.execute("insert into Config values (?,?)", ("Images.SaveImagesLocally.NameTemplates." + k, json.dumps(d + v)))
    # "Old" was handed off long ago: its poster and one card are in Kometa's folder, the other card isn't
    c.execute(f"insert into SavedItems values ('7',?,'1',{','.join('?' * len(cols))})", [LIB] + [int(k in ("poster", "titlecard")) for k in h.LEFT_TYPES])
    c.executemany("insert into ImageFiles values ('1','7',?,?,?)", [("poster", None, None), ("titlecard", 1, 1), ("titlecard", 1, 2)])
    c.commit(); c.close()
    A, ST = os.path.join(t, "assets", LIB), os.path.join(t, "staging", LIB)
    os.makedirs(A)
    ini = os.path.join(t, "h.ini")

    def go(on="on"):
        with open(ini, "w") as f:
            f.write(f"[paths]\nstaging={t}/staging\nassets={t}/assets\nkometa_config={t}/none.yml\ndata={t}/data\naura_db={db}\n"
                    f"[plex]\nurl=http://127.0.0.1:9\ntoken=x\n[options]\ndiscord_webhook=none\nepisode_matching=off\nplaceholders={on}\n")
        h.run(argparse.Namespace(config=ini, dry_run=False, loop=False))
    def again():                                          # as if an hour went by
        p = os.path.join(t, "data", "state.json"); st = json.load(open(p)); st["stubs_at"] = 0; json.dump(st, open(p, "w"))
    read = lambda p: open(p, "rb").read() if os.path.exists(p) else None

    put(f"{A}/Old (1999).jpg", b"old poster"); put(f"{A}/Old (1999)_S01E01.jpg", b"old card")
    put(f"{ST}/{ID}/poster.jpg", b"P" * 500 + TAG); put(f"{ST}/{ID}/S01E01.jpg", b"C" * 500 + TAG); put(f"{ST}/{ID}/S01E02.jpg", b"no tag" * 50)
    go()
    assert read(f"{A}/Show (2024).jpg") == b"P" * 500 + TAG and read(f"{A}/Show (2024)_S01E02.jpg")
    assert read(f"{ST}/{ID}/poster.jpg") == TAG and read(f"{ST}/{ID}/S01E01.jpg") == TAG, "handed off: only the end line is left"
    assert read(f"{ST}/{ID}/S01E02.jpg") is None, "a file AURA didn't save is deleted as before"
    assert h.is_stub(f"{ST}/7/poster.jpg") and h.is_stub(f"{ST}/7/S01E01.jpg"), "already in Kometa's folder: gets one"
    assert not os.path.exists(f"{ST}/7/S01E02.jpg"), "not in Kometa's folder: none"

    go(); again(); go()                                   # placeholders are never handed off themselves
    assert read(f"{A}/Show (2024).jpg") == b"P" * 500 + TAG and read(f"{A}/Old (1999).jpg") == b"old poster"
    assert not os.path.isdir(os.path.join(t, "data", "replaced")), "nothing was replaced"

    put(f"{ST}/{ID}/poster.jpg", b"N" * 600 + TAG)        # AURA saves a new version over the placeholder
    go()
    assert read(f"{A}/Show (2024).jpg") == b"N" * 600 + TAG and read(f"{ST}/{ID}/poster.jpg") == TAG

    os.remove(f"{A}/Show (2024)_S01E01.jpg"); again(); go()   # gone from Kometa's folder: so is its placeholder
    assert not os.path.exists(f"{ST}/{ID}/S01E01.jpg") and h.is_stub(f"{ST}/{ID}/poster.jpg")

    NAMES[ID] = ["Show (2024) {tmdb-226637}"]; again(); go()  # media folder renamed: images follow
    assert read(f"{A}/Show (2024) {{tmdb-226637}}.jpg") == b"N" * 600 + TAG and h.is_stub(f"{ST}/{ID}/poster.jpg")

    keep = NAMES.pop("7"); again(); go()                  # not in Plex for a moment: left alone
    assert h.is_stub(f"{ST}/7/poster.jpg"); NAMES["7"] = keep

    go("off")
    assert not any(f for _, _, f in os.walk(os.path.join(t, "staging"))), "turned off: all removed"
    put(f"{ST}/{ID}/poster.jpg", b"Z" * 500 + TAG); go("off")
    assert not os.path.exists(f"{ST}/{ID}/poster.jpg"), "off: deleted after the hand-off"

    # the README's recommended templates: by folder name
    c = sqlite3.connect(db); c.execute("update Config set value = replace(value, 'TMDBID', 'FolderName')"); c.commit(); c.close()
    os.remove(os.path.join(t, "data", "state.json")); go()
    assert h.is_stub(f"{ST}/Old (1999)/poster.jpg") and not os.path.exists(f"{ST}/7"), "folder-name templates"
print("placeholders: ok")
