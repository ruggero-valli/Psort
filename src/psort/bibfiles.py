"""Bibliography files: read BibTeX (.bib) and RIS (.ris), write BibTeX. Standard library only.

Reading returns one dict per entry, in the same shape for both formats:
    {"title", "authors": ["Given Family", ...], "abstract", "year", "doi", "arxiv_id",
     "date_added" (YYYY-MM-DD or None), "journal", "tags": [...], "extra": {...}}
BibTeX is what Zotero, Mendeley, JabRef, BibDesk, Paperpile, ADS and Google Scholar all export.
"""
import re
import unicodedata

# ------------------------------------------------------------------ identifiers

NEW_ID = r"\d{4}\.\d{4,5}"
OLD_ID = r"[a-z\-]+(?:\.[A-Z]{2})?/\d{7}"
ARXIV_IN_TEXT = re.compile(rf"(?:arxiv\.org/(?:abs|pdf)/|arxiv:\s*|10\.48550/arxiv\.)({NEW_ID}|{OLD_ID})", re.I)
ADS_ARXIV = re.compile(r"\b\d{4}arXiv(\d{4})(\d{5})[A-Z]\b")       # ADS bibcode of an arXiv preprint (2015-)
ARXIV_BARE = re.compile(rf"^\s*(?:arxiv:\s*)?({NEW_ID}|{OLD_ID})(?:v\d+)?\s*$", re.I)
DOI = re.compile(r"(10\.\d{4,9}/\S+)")
DAY = re.compile(r"(\d{4}-\d{2}-\d{2})")


def find_arxiv_id(*texts, bare=False):
    """First arXiv id in the texts (a URL, "arXiv:…"; with bare=True also a plain id)."""
    for t in texts:
        if not t:
            continue
        m = (ARXIV_BARE.match(t) if bare else None) or ARXIV_IN_TEXT.search(t)
        if m:
            return re.sub(r"v\d+$", "", m.group(1))
        m = ADS_ARXIV.search(t)
        if m:
            return f"{m.group(1)}.{m.group(2)}"
    return None


def clean_doi(text):
    m = DOI.search(text or "")
    return m.group(1).rstrip(".,;").lower() if m else None


# ------------------------------------------------------------------ LaTeX -> text

ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304",
           ".": "\u0307", "c": "\u0327", "v": "\u030c", "u": "\u0306", "H": "\u030b", "k": "\u0328",
           "r": "\u030a"}
LETTERS = {"aa": "å", "AA": "Å", "o": "ø", "O": "Ø", "ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ",
           "l": "ł", "L": "Ł", "i": "ı", "j": "ȷ"}


def _accent(m):
    letter = "i" if m.group(2) == "\\i" else m.group(2)
    return unicodedata.normalize("NFC", letter + ACCENTS[m.group(1)])


SYMBOL_ACCENT = re.compile(r"\\([`'^\"~=.])\s*\{?(\\i|[A-Za-z])\}?")      # \"o  \"{o}  \'{\i}
LETTER_ACCENT = re.compile(r"\\([cvuHkr])(?:\s+|\s*\{)(\\i|[A-Za-z])\}?")   # \c{c}  \v s
SPECIAL = re.compile(r"\\(aa|AA|ss|ae|AE|oe|OE|o|O|l|L|i|j)(?![A-Za-z])\s?")


TEXT_SYMBOLS = {"textasciitilde": "∼", "textless": "<", "textgreater": ">", "textbackslash": "\\",
                "textasciicircum": "^", "textunderscore": "_", "textbar": "|", "textbraceleft": "{",
                "textbraceright": "}", "textendash": "–", "textemdash": "—", "textdegree": "°"}
TEXT_SYMBOL = re.compile(r"\{?\\(" + "|".join(TEXT_SYMBOLS) + r")(?![A-Za-z])\}?")


def latex_to_text(s):
    """Accents and special letters to Unicode; braces and `~` removed outside $math$ (kept for KaTeX).
    An escaped \\$ is a dollar sign, not math."""
    if not s:
        return ""
    parts = re.split(r"((?<!\\)\$(?:[^$\\]|\\.)*(?<!\\)\$)", s)
    out = []
    for k, part in enumerate(parts):
        if k % 2:                                   # inside $...$: leave for KaTeX
            out.append(part)
            continue
        part = TEXT_SYMBOL.sub(lambda m: TEXT_SYMBOLS[m.group(1)], part)   # Zotero: {\textless}
        part = SYMBOL_ACCENT.sub(_accent, part)
        part = LETTER_ACCENT.sub(_accent, part)
        part = SPECIAL.sub(lambda m: LETTERS[m.group(1)], part)
        part = re.sub(r"\\([&%#_${}])", r"\1", part)
        part = re.sub(r"\\(?:text(?:it|bf|rm|sc|sl|tt|sf|up)|emph|mathrm|it|bf|em|rm|sc|sl|tt|sf)(?![A-Za-z])\s*",
                      "", part)
        part = part.replace("~", " ").replace("{", "").replace("}", "")
        out.append(part)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def person(name):
    """'Family, Given' / 'Family, Jr., Given' / 'Given Family' -> 'Given Family' (LaTeX cleaned)."""
    name = name.strip()
    if name.startswith("{") and name.endswith("}") and _depth_zero_split(name[1:-1], ",") == [name[1:-1]]:
        return latex_to_text(name)                  # {Fermi-LAT Collaboration}: one corporate name
    parts = [p.strip() for p in _depth_zero_split(name, ",")]
    if len(parts) == 2:
        name = f"{parts[1]} {parts[0]}"
    elif len(parts) >= 3:
        name = f"{parts[2]} {parts[0]} {parts[1]}"
    return latex_to_text(name)


def _depth_zero_split(s, sep):
    """Split on `sep` (a string or a compiled regex) outside braces."""
    out, depth, start, i = [], 0, 0, 0
    pattern = sep if hasattr(sep, "match") else None
    while i < len(s):
        ch = s[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif depth == 0:
            m = pattern.match(s, i) if pattern else (sep if s.startswith(sep, i) else None)
            if m:
                out.append(s[start:i])
                i += m.end() - i if pattern else len(sep)
                start = i
                continue
        i += 1
    out.append(s[start:])
    return out


AND = re.compile(r"\s+and\s+", re.I)


def split_authors(field):
    return [person(a) for a in _depth_zero_split(field or "", AND) if a.strip()]


# ------------------------------------------------------------------ BibTeX

MONTHS = {m: str(k) for k, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


class BibTeXError(ValueError):
    pass


def parse_bibtex_entries(text, errors=None):
    """[(entry_type, key, {field: raw value})] with @string macros expanded; @comment/@preamble skipped.

    A malformed entry raises BibTeXError; with an `errors` list it is skipped instead and
    (entry key or "line N", message) appended, and reading goes on at the next line starting with "@".
    """
    macros = dict(MONTHS)
    out, i = [], 0
    while True:
        i = text.find("@", i)
        if i < 0:
            return out
        try:
            entry, i = _parse_one(text, i, macros)
        except BibTeXError as e:
            if errors is None:
                raise
            m = re.compile(r"@\s*[A-Za-z]+\s*[{(]\s*([^,\s]+)\s*,").match(text, i)
            errors.append((m.group(1) if m else f"line {_line(text, i)}", str(e)))
            nxt = re.compile(r"^\s*@", re.M).search(text, i + 1)
            i = nxt.end() - 1 if nxt else len(text)
            continue
        if entry:
            out.append(entry)


def _parse_one(text, i, macros):
    """Parse the item at text[i] == "@": (entry or None, index after it)."""
    n = len(text)
    m = re.compile(r"@\s*([A-Za-z]+)\s*([{(])").match(text, i)
    if not m:
        return None, i + 1
    kind, close = m.group(1).lower(), "}" if m.group(2) == "{" else ")"
    j = m.end()
    if kind in ("comment", "preamble"):
        return None, _skip_group(text, j - 1)
    if kind == "string":
        name, j = _read_name(text, j)
        j = _expect(text, j, "=")
        value, j = _read_value(text, j, macros)
        macros[name.lower()] = value
        return None, _skip_ws(text, j) + 1
    k = text.find(",", j)
    if k < 0:
        raise BibTeXError(f"entry without fields at line {_line(text, i)}")
    key, j, fields = text[j:k].strip(), k + 1, {}
    while True:
        j = _skip_ws(text, j)
        if j >= n or text[j] == close:
            break
        name, j = _read_name(text, j)
        j = _expect(text, j, "=")
        value, j = _read_value(text, j, macros)
        fields[name.lower()] = value
        j = _skip_ws(text, j)
        if j < n and text[j] == ",":
            j += 1
    return (kind, key, fields), j + 1


def _line(text, j):
    return text.count("\n", 0, j) + 1


def _escaped(text, k):
    """True if text[k] follows an odd number of backslashes (\\{ is a literal brace, as biber and Zotero
    read it)."""
    b = k
    while b > 0 and text[b - 1] == "\\":
        b -= 1
    return (k - b) % 2 == 1


def _skip_ws(text, j):
    while j < len(text) and text[j].isspace():
        j += 1
    return j


def _expect(text, j, ch):
    j = _skip_ws(text, j)
    if j >= len(text) or text[j] != ch:
        raise BibTeXError(f"expected {ch!r} at line {_line(text, j)}")
    return j + 1


def _read_name(text, j):
    j = _skip_ws(text, j)
    m = re.compile(r"[^\s=,{}()\"#]+").match(text, j)
    if not m:
        raise BibTeXError(f"expected a field name at line {_line(text, j)}")
    return m.group(0), m.end()


def _skip_group(text, j):
    """j at an opening brace/paren: return the index after its match."""
    open_, close = text[j], "}" if text[j] == "{" else ")"
    depth = 0
    for k in range(j, len(text)):
        if _escaped(text, k):
            continue
        if text[k] == open_:
            depth += 1
        elif text[k] == close:
            depth -= 1
            if depth == 0:
                return k + 1
    raise BibTeXError(f"unbalanced {open_!r} at line {_line(text, j)}")


def _read_value(text, j, macros):
    """value = part (# part)*, part = {braced} | "quoted" | number | macro."""
    parts = []
    while True:
        j = _skip_ws(text, j)
        if j >= len(text):
            raise BibTeXError("unexpected end of file in a value")
        ch = text[j]
        if ch == "{":
            end = _skip_group(text, j)
            parts.append(text[j + 1:end - 1])
            j = end
        elif ch == '"':
            depth, k = 0, j + 1
            while k < len(text) and not (text[k] == '"' and depth == 0 and text[k - 1] != "\\"):
                if not _escaped(text, k):
                    depth += {"{": 1, "}": -1}.get(text[k], 0)
                k += 1
            parts.append(text[j + 1:k])
            j = k + 1
        else:
            m = re.compile(r"[^\s,#{}()\"]+").match(text, j)
            if not m:
                raise BibTeXError(f"bad value at line {_line(text, j)}")
            word = m.group(0)
            parts.append(word if word.isdigit() else macros.get(word.lower(), word))
            j = m.end()
        k = _skip_ws(text, j)
        if k < len(text) and text[k] == "#":
            j = k + 1
            continue
        return "".join(parts), j


def _keywords(s):
    return [t.strip() for t in re.split(r"[,;]", latex_to_text(s)) if t.strip()]


def item_from_bibtex(kind, key, f):
    eprint = f.get("eprint", "")
    arxiv = (find_arxiv_id(eprint, f.get("arxivid"), f.get("arxiv"), bare=True)
             if (f.get("archiveprefix", "").lower() in ("arxiv", "") or f.get("arxivid") or f.get("arxiv")) else None)
    arxiv = arxiv or find_arxiv_id(f.get("url"), f.get("doi"), f.get("adsurl"), f.get("journal"),
                                   f.get("journaltitle"), f.get("note"), f.get("howpublished"))
    year = re.search(r"\d{4}", f.get("year", "") or f.get("date", ""))
    added = next((m.group(1) for name in ("date-added", "timestamp", "added-at", "creationdate", "urldate")
                  for m in [DAY.search(f.get(name, ""))] if m), None)
    bibcode = re.search(r"abs/(\d{4}[A-Za-z&.]{5}[\w.]{4}[A-Za-z.\d]{5}[A-Z])", f.get("adsurl", ""))
    return {
        "title": latex_to_text(f.get("title", "")),
        "authors": split_authors(f.get("author") or f.get("editor", "")),
        "abstract": latex_to_text(f.get("abstract", "")),
        "year": int(year.group(0)) if year else None,
        "doi": clean_doi(f.get("doi", "")),
        "arxiv_id": arxiv,
        "date_added": added,
        "journal": latex_to_text(f.get("journal") or f.get("booktitle") or f.get("journaltitle", "")),
        "tags": _keywords(f.get("keywords", "")),
        "extra": {k: v for k, v in (("key", key), ("type", kind), ("url", f.get("url")),
                                    ("ads_bibcode", bibcode.group(1) if bibcode else None)) if v},
    }


def read_bibtex(text, errors=None):
    return [item_from_bibtex(*e) for e in parse_bibtex_entries(text, errors)]


# ------------------------------------------------------------------ RIS

def read_ris(text):
    """RIS records ("TY  - JOUR" … "ER  -")."""
    items, rec = [], None
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])  -\s?(.*)$", line.rstrip())
        if not m:
            if rec is not None and rec.get("_last") and line.strip():   # continuation line
                rec[rec["_last"]][-1] += " " + line.strip()
            continue
        tag, value = m.groups()
        if tag == "TY":
            rec = {}
        elif tag == "ER":
            if rec is not None:
                items.append(_item_from_ris(rec))
            rec = None
        elif rec is not None:
            rec.setdefault(tag, []).append(value.strip())
            rec["_last"] = tag
    return items


def _item_from_ris(r):
    first = lambda *tags: next((r[t][0] for t in tags if r.get(t)), "")
    authors = [a for t in ("AU", "A1") for a in r.get(t, [])]
    date = first("PY", "Y1", "DA")
    year = re.search(r"\d{4}", date)
    urls = r.get("UR", []) + r.get("L1", []) + r.get("L2", [])
    added = DAY.search(first("Y2").replace("/", "-"))
    return {
        "title": latex_to_text(first("TI", "T1", "CT")),
        "authors": [person(a) for a in authors],
        "abstract": latex_to_text(first("AB", "N2")),
        "year": int(year.group(0)) if year else None,
        "doi": clean_doi(first("DO")) or next((clean_doi(u) for u in urls if "doi.org" in u), None),
        "arxiv_id": find_arxiv_id(*urls, first("DO"), first("AN"), first("M1"), first("ID")),
        "date_added": added.group(1) if added else None,
        "journal": latex_to_text(first("JO", "JF", "T2", "JA")),
        "tags": r.get("KW", []),
        "extra": {"url": urls[0]} if urls else {},
    }


def format_of(text, suffix=""):
    """'ris' or 'bibtex', by file extension, else by content."""
    if suffix in (".ris", ".bib"):
        return "ris" if suffix == ".ris" else "bibtex"
    return "ris" if re.search(r"^TY  - ", text, re.M) else "bibtex"


def read_text(text, suffix="", errors=None):
    return read_ris(text) if format_of(text, suffix) == "ris" else read_bibtex(text, errors)


# ------------------------------------------------------------------ BibTeX export

def _bib_escape(s):
    return re.sub(r"(?<!\\)([&%#])", r"\\\1", s or "")


def bibtex_key(p, used):
    family = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", (p["authors"] or ["anon"])[0].split()[-1].lower()))
    word = next((w for w in re.findall(r"[a-z]+", (p.get("title") or "").lower()) if len(w) > 3), "paper")
    base = f"{family or 'anon'}{p.get('year') or ''}{word}"
    key, k = base, 1
    while key in used:
        k += 1
        key = f"{base}{k}"
    used.add(key)
    return key


def to_bibtex(papers):
    """BibTeX for papers (dicts as returned by db.get_paper)."""
    used, out = set(), []
    for p in papers:
        fields = [("title", "{" + _bib_escape(p["title"]) + "}"),
                  ("author", " and ".join(p["authors"]) or "Anonymous"),
                  ("year", str(p["year"]) if p.get("year") else None)]
        if p.get("arxiv_id"):
            fields += [("eprint", p["arxiv_id"]), ("archivePrefix", "arXiv"),
                       ("primaryClass", p.get("primary_category")),
                       ("url", f"https://arxiv.org/abs/{p['arxiv_id']}")]
        fields += [("doi", p.get("doi")), ("journal", _bib_escape(p.get("journal_ref"))),
                   ("abstract", _bib_escape(p.get("abstract")))]
        kind = "article" if p.get("journal_ref") or p.get("doi") else "misc"
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
        out.append(f"@{kind}{{{bibtex_key(p, used)},\n{body}\n}}\n")
    return "\n".join(out)
