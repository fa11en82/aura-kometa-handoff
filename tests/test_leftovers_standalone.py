"""Standalone images (AURA's SavedAssets: one image kept for one spot, next to the saved set) aren't leftovers, and
they don't make the set cover a season it has no cards for. Older AURA has no SavedAssets table."""
import importlib.util, os, sqlite3, tempfile
sp = importlib.util.spec_from_file_location("h", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aura-kometa-handoff.py")); h = importlib.util.module_from_spec(sp); sp.loader.exec_module(h)
LIB, SHOW, ID = "TV Shows", "Show (2010)", "15260"
CARDS = ["S01E01", "S01E02", "S02E01"]                    # what the saved set holds


def run(extra, alone, table=True, rule=None, emap=None, chosen=("titlecard", "season_poster"), have=CARDS + ["Season01"], lib2=LIB):
    """the images removed as leftovers; alone = [(type, season, episode)] standalone images saved in AURA"""
    with tempfile.TemporaryDirectory() as t:
        lib, stage = os.path.join(t, "assets", LIB), os.path.join(t, "staging"); os.makedirs(lib); os.makedirs(stage)
        db = os.path.join(t, "AURA.db"); c = sqlite3.connect(db)
        cols = list(h.LEFT_TYPES.values())
        c.execute(f"create table SavedItems (tmdb_id, library_title, poster_set_id, {', '.join(cols)})")
        c.execute("create table ImageFiles (poster_set_id, item_tmdb_id, image_type, image_season_number, image_episode_number)")
        c.execute(f"insert into SavedItems values (?,?,'1',{','.join('?' * len(cols))})", [ID, LIB] + [int(k in chosen) for k in h.LEFT_TYPES])
        for x in CARDS:
            c.execute("insert into ImageFiles values ('1',?,'titlecard',?,?)", (ID, int(x[1:3]), int(x[4:])))
        c.execute("insert into ImageFiles values ('1',?,'season_poster',1,null)", (ID,))
        if table:
            c.execute("create table SavedAssets (tmdb_id, library_title, image_type, season_number, episode_number, removed)")
            for typ, sn, en in alone:                     # AURA writes -1 for "no season/episode"
                c.execute("insert into SavedAssets values (?,?,?,?,?,0)", (ID, lib2, typ, sn, en))
        c.commit(); c.close()
        for x in list(have) + list(extra):
            open(os.path.join(lib, f"{SHOW}{'' if x == 'poster' else '_' + x}.jpg"), "wb").write(b"x")

        class S:
            aura_db, layout, assets, keep_days = db, "flat", os.path.join(t, "assets"), 14
            replaced = os.path.join(t, "replaced")
            def library_dir(self, l): return os.path.join(self.assets, l)
        gone = []
        h._index.clear()
        h.remove_leftovers(S(), {"done": {}}, {}, {(LIB, ID): ([SHOW], stage, "tv/" + ID)}, set(), True,
                           {(LIB, ID): emap} if emap else {}, gone, rule)
        return sorted(x[2] for x in gone)


def check(what, got, want):
    assert got == want, f"{what}: {got}, expected {want}"


check("no standalone image: cleaned as before", run(["S01E03"], []), ["S01E03"])
check("older AURA without the table", run(["S01E03"], [], table=False), ["S01E03"])
check("standalone card in a season of the set", run(["S01E03", "S01E04"], [("titlecard", 1, 3)]), ["S01E04"])
check("standalone season poster", run(["Season02", "Season03"], [("season_poster", 2, -1)]), ["Season03"])
check("standalone season 0 card: the user's other specials stay", run(["S00E01", "S00E02"], [("titlecard", 0, 1)]), [])
check("standalone card in the set's own spot", run(["S01E03"], [("titlecard", 1, 2)]), ["S01E03"])
check("standalone card not in Kometa's folder yet: cleanup still runs", run(["S01E04"], [("titlecard", 1, 3)]), ["S01E04"])
check("standalone poster", run(["poster", "S01E03"], [("poster", -1, -1)]), ["S01E03"])
check("another library's standalone image doesn't count", run(["S01E03"], [("titlecard", 1, 3)], lib2="Anime"), ["S01E03"])
RULE = {(LIB, SHOW): [(None, "tmdb", {}, 1)]}
FULL = {"S1E1": "S1E1", "S1E2": "S1E2", "S2E1": "S2E1"}
check("episodes.txt, the standalone card wasn't in this run: it isn't known where it went",
      run(["S01E05"], [("titlecard", 1, 3)], rule=RULE, emap=FULL), [])
check("episodes.txt, the standalone card came along under another number",
      run(["S01E05", "S01E06"], [("titlecard", 1, 3)], rule=RULE, emap={**FULL, "S1E3": "S1E5"}), ["S01E06"])
print("ok")
