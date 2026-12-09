"""Author names: normalisation and affinity from your library.

Names are reduced to "family + first initial" so that "Selma E. de Mink", "S. E. de Mink" and
"S. de Mink" all become "de mink s". Accents are removed. Particles (de, van, von, …) stay in the
family name.
"""
import json
import re
import unicodedata
from collections import Counter

PARTICLES = {"de", "van", "von", "der", "den", "del", "della", "di", "da", "du", "le", "la",
             "dos", "das", "ter", "ten", "zu", "op", "het", "st", "st."}
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
MAX_AUTHORS = 25   # for big collaborations only the first 20 and last 5 authors are considered


def norm(name):
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z\s\-'.]", " ", s)
    toks = [t for t in re.split(r"[\s]+", s.replace(".", ". ")) if t and t not in SUFFIXES]
    toks = [t.strip(".") or t for t in toks]
    toks = [t for t in toks if t]
    if not toks:
        return ""
    fam = [toks[-1]]
    i = len(toks) - 2
    while i >= 0 and toks[i] in PARTICLES:
        fam.insert(0, toks[i])
        i -= 1
    initial = toks[0][0] if i >= 0 else ""
    return " ".join(fam) + (" " + initial if initial else "")


def keys(authors):
    """Normalised keys of a paper's authors (first 20 + last 5 for long lists), order kept."""
    if len(authors) > MAX_AUTHORS:
        authors = authors[:20] + authors[-5:]
    out = []
    for a in authors:
        k = norm(a)
        if k and k not in out:
            out.append(k)
    return out


def library_counts(con):
    """Counter: normalised author -> number of library papers (Zotero) with that author."""
    c = Counter()
    paper_keys = {}
    for pid, auth in con.execute(
            "SELECT p.id, p.authors FROM papers p WHERE p.id IN (SELECT paper_id FROM active_library)"):
        ks = keys(json.loads(auth or "[]"))
        paper_keys[pid] = ks
        c.update(ks)
    return c, paper_keys
