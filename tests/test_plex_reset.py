"""Leftovers in Plex: Plex's own image is put back for removed leftovers (a fake Plex, no network)."""
import importlib.util, sys, os, time
sp = importlib.util.spec_from_file_location("h", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aura-kometa-handoff.py")); h = importlib.util.module_from_spec(sp); sp.loader.exec_module(h)
class P:
    def __init__(s): s.sent=[]; s.fail=True
    def get(s, path):
        if path.endswith("/children") and path.startswith("/library/metadata/1/"):
            return {"Metadata":[{"index":0,"ratingKey":"10"},{"index":2,"ratingKey":"12"}]}
        if path == "/library/metadata/12/children": return {"Metadata":[{"index":5,"ratingKey":"125"}]}
        if path == "/library/metadata/10/posters":
            if s.fail: s.fail=False; raise OSError("Plex busy")
            return {"Metadata":[{"ratingKey":"upload://posters/x","selected":True},{"ratingKey":"metadata://posters/agent"}]}
        if path == "/library/metadata/1/arts": return {"Metadata":[{"ratingKey":"upload://art/y","selected":True}]}
        if path == "/library/metadata/125/posters": return {"Metadata":[{"ratingKey":"upload://p","selected":True},{"ratingKey":"media://frame"}]}
        if path == "/library/metadata/12/arts": return {"Metadata":[{"ratingKey":"https://tvdb/a.jpg","selected":True}]}
        raise AssertionError(path)
    def send(s, m, path): s.sent.append((m, path))
class F:
    def __init__(s): s.plex=P()
    def by_folder(s, lib, folder): return ("9", {"ratingKey":"1"}) if folder=="Show (2020)" else (None, None)
class S: keep_days=14
f, st, now = F(), {}, time.time()
rem=[("TV","Show (2020)","Season00"),("TV","Show (2020)","background"),("TV","Show (2020)","S02E05"),("TV","Show (2020)","Season02_background"),("TV","Gone (1999)","poster"),("TV","Show (2020)","S03E01")]
need = h.reset_leftovers(S, st, f, rem, False, now)
assert f.plex.sent == [("PUT", "/library/metadata/125/poster?url=media%3A%2F%2Fframe")], f.plex.sent      # episode: video frame
assert need == [("TV/Show (2020)_background", "Plex has no image of its own for it")], need          # only uploads: told
assert list(st["plex_reset"]) == ["TV|Show (2020)|Season00"], st                                    # Plex error: retried
f.plex.sent = []
need = h.reset_leftovers(S, st, f, [], False, now + 900)
assert f.plex.sent == [("PUT", "/library/metadata/10/poster?url=metadata%3A%2F%2Fposters%2Fagent")], f.plex.sent
assert need == [] and st["plex_reset"] == {}, (need, st)
st2, f2 = {}, F(); f2.plex.fail = False
h.reset_leftovers(S, st2, f2, rem[:1], True, now)
assert f2.plex.sent == [] and st2["plex_reset"] == {}, (f2.plex.sent, st2)                          # dry run: nothing
print("plex reset: ok")
