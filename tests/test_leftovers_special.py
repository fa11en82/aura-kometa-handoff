"""Leftovers of a show with an episodes.txt line: a run that brings only its logo must not remove cards the line placed
under other numbers (Firefly's DVD order: the set's S00E01-S00E03 are S01E12-S01E14)."""
import importlib.util, json, os, sqlite3, sys, tempfile
sp = importlib.util.spec_from_file_location("h", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aura-kometa-handoff.py")); h = importlib.util.module_from_spec(sp); sp.loader.exec_module(h)
LIB, SHOW = "TV Shows", "Firefly (2002)"


def run(rule, emap, extra=("S01E12", "S01E13", "S01E14"), epmapped=None):
    """what is left of the title cards after a hand-off of the logo (emap None) or of the cards"""
    with tempfile.TemporaryDirectory() as t:
        lib, stage = os.path.join(t, "assets", LIB), os.path.join(t, "staging"); os.makedirs(lib); os.makedirs(stage)
        db = os.path.join(t, "AURA.db"); c = sqlite3.connect(db)
        cols = list(h.LEFT_TYPES.values())
        c.execute(f"create table SavedItems (tmdb_id, library_title, poster_set_id, {', '.join(cols)})")
        c.execute("create table ImageFiles (poster_set_id, item_tmdb_id, image_type, image_season_number, image_episode_number)")
        for sid, col in (("1", "titlecard_selected"), ("2", "logo_selected")):
            c.execute(f"insert into SavedItems values (?,?,?,{','.join('?' * len(cols))})", ["1437", LIB, sid] + [int(x == col) for x in cols])
        for s, e in [(1, n) for n in range(1, 12)] + [(0, 1), (0, 2), (0, 3)]:
            c.execute("insert into ImageFiles values ('1','1437','titlecard',?,?)", (s, e))
        c.execute("insert into ImageFiles values ('2','1437','logo',null,null)"); c.commit(); c.close()
        cards = [f"S01E{n:02d}" for n in range(1, 12)] + ["S00E01", "S00E02", "S00E03"] + list(extra)
        for x in cards + ["logo"]:
            open(os.path.join(lib, f"{SHOW}_{x}.jpg"), "wb").write(b"x")

        class S:
            aura_db, layout, assets, keep_days = db, "flat", os.path.join(t, "assets"), 14
            replaced = os.path.join(t, "replaced")
            def library_dir(self, l): return os.path.join(self.assets, l)
        gone = []
        h._index.clear()
        h.remove_leftovers(S(), {"done": {}, "epmapped": epmapped or {}}, {}, {(LIB, "1437"): ([SHOW], stage, "tv/1437")}, set(), True,
                           {(LIB, "1437"): emap} if emap else {}, gone, rule)
        return sorted(x[2] for x in gone)


RULE = {(LIB, SHOW): [(None, "number", {}, 1)]}
FULL = {**{f"S1E{n}": f"S1E{n}" for n in range(1, 12)}, **{f"S0E{n}": f"S1E{n + 11}" for n in (1, 2, 3)}}
got = run(RULE, None); assert got == [], f"logo only, episodes.txt line: {got}"
got = run(RULE, {"S0E1": "S1E12"}); assert got == [], f"one new card of the set: {got}"
got = run({}, None, epmapped={f"{LIB}|1437": 1.0}); assert got == [], f"placed by a line before: {got}"
got = run(RULE, FULL, extra=("S01E12", "S01E13", "S01E14", "S01E15")); assert got == ["S01E15"] , f"whole set placed: {got}"
got = run({}, None); assert got == ["S01E12", "S01E13", "S01E14"], f"ordinary show, still cleaned: {got}"
print("ok")
