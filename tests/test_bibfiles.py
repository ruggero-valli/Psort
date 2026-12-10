"""Reading .bib / .ris files and writing BibTeX."""
import pytest

from zenith_papers import bibfiles, db, fetch, imports
from zenith_papers.bibfiles import latex_to_text, person

ADS = r"""
@string{apj = "The Astrophysical Journal"}
@comment{ exported from ADS @ignored{not an entry} }
@ARTICLE{2017A&A...604A..55D,
       author = {{de Mink}, Selma E. and {G{\"o}tberg}, Ylva and Mart{\'\i}n, J. and {Fermi-LAT Collaboration}},
        title = "{The $M_{\odot}$ {Wolf-Rayet} problem: {\it binary} stars \& tides}",
      journal = apj,
     keywords = {Astrophysics - Solar and Stellar Astrophysics, binaries: close},
         year = 2017,
        month = jun,
       volume = {604},
          doi = {10.1051/0004-6361/201730543},
archivePrefix = {arXiv},
       eprint = {1705.01234},
 primaryClass = {astro-ph.SR},
       adsurl = {https://ui.adsabs.harvard.edu/abs/2017A&A...604A..55D},
     abstract = {We study {\em binaries}.
                 Second line.}
}
"""

ZOTERO = r"""
@misc{smith_survey_2021,
	title = {A survey of {Be} stars},
	url = {http://arxiv.org/abs/2101.00001v2},
	author = {Smith, Jr., John and Müller, Anna},
	year = {2021},
	note = {arXiv:2101.00001 [astro-ph]},
	urldate = {2023-05-17},
	keywords = {Be stars; spectroscopy},
}

@article{old_classic,
  title = "Mass loss from close binaries",
  author = "Paczy{\'n}ski, B.",
  journal = "Annual Review",
  year = "1971",
  doi = "https://doi.org/10.1146/ANNUREV.aa.09.090171.001151",
  timestamp = {2024-02-03T10:00:00.000+0100},
}
@article{no_title, author = {X, Y}, year = 2000}
@book(parenthesised, title = {Stellar Structure} # " and " # {Evolution}, author = {Kippenhahn, R.}, date-added = {2022-01-01 12:00:00 +0000})
"""

RIS = """TY  - JOUR
AU  - de Mink, Selma E.
AU  - Langer, N.
TI  - Rotational mixing in massive
  binaries
AB  - An abstract.
PY  - 2009/03/01
DO  - 10.1051/0004-6361/200811439
UR  - https://arxiv.org/abs/0902.1751
JO  - A&A
KW  - binaries
KW  - rotation
Y2  - 2020/06/30
ER  -
TY  - BOOK
TI  - Only a title
ER  -
"""


def test_latex_to_text():
    assert latex_to_text(r"G{\"o}tberg") == "Götberg"
    assert latex_to_text(r"Mart{\'\i}n") == "Martín"
    assert latex_to_text(r"Fran\c{c}ois \v{S}tefan {\o}stergaard \AA{}ke Stra\ss e") == \
        "François Štefan østergaard Åke Straße"
    assert latex_to_text(r"Mass $M_{\odot}$ and {CO} \& {H}e~II") == r"Mass $M_{\odot}$ and CO & He II"
    assert latex_to_text(r"\textit{in situ}") == "in situ"
    assert latex_to_text("") == ""


def test_person():
    assert person("de Mink, Selma E.") == "Selma E. de Mink"
    assert person("{de Mink}, Selma E.") == "Selma E. de Mink"
    assert person("Smith, Jr., John") == "John Smith Jr."
    assert person("{Fermi-LAT Collaboration}") == "Fermi-LAT Collaboration"
    assert person("Ylva Götberg") == "Ylva Götberg"


def test_ads_export():
    (it,) = bibfiles.read_bibtex(ADS)
    assert it["authors"] == ["Selma E. de Mink", "Ylva Götberg", "J. Martín", "Fermi-LAT Collaboration"]
    assert it["title"] == r"The $M_{\odot}$ Wolf-Rayet problem: binary stars & tides"
    assert it["journal"] == "The Astrophysical Journal"            # @string macro
    assert it["year"] == 2017 and it["arxiv_id"] == "1705.01234"
    assert it["doi"] == "10.1051/0004-6361/201730543"
    assert it["abstract"] == "We study binaries. Second line."
    assert it["tags"] == ["Astrophysics - Solar and Stellar Astrophysics", "binaries: close"]
    assert it["extra"]["ads_bibcode"] == "2017A&A...604A..55D" and it["extra"]["key"] == "2017A&A...604A..55D"


def test_zotero_and_other_exports():
    items = {it["extra"]["key"]: it for it in bibfiles.read_bibtex(ZOTERO)}
    s = items["smith_survey_2021"]
    assert s["arxiv_id"] == "2101.00001" and s["authors"] == ["John Smith Jr.", "Anna Müller"]
    assert s["date_added"] == "2023-05-17" and s["tags"] == ["Be stars", "spectroscopy"]
    c = items["old_classic"]
    assert c["authors"] == ["B. Paczyński"] and c["year"] == 1971 and c["arxiv_id"] is None
    assert c["doi"] == "10.1146/annurev.aa.09.090171.001151" and c["date_added"] == "2024-02-03"
    b = items["parenthesised"]
    assert b["title"] == "Stellar Structure and Evolution" and b["date_added"] == "2022-01-01"
    assert items["no_title"]["title"] == ""


def test_ris():
    a, b = bibfiles.read_ris(RIS)
    assert a["authors"] == ["Selma E. de Mink", "N. Langer"]
    assert a["title"] == "Rotational mixing in massive binaries"        # continuation line
    assert (a["year"], a["doi"], a["arxiv_id"]) == (2009, "10.1051/0004-6361/200811439", "0902.1751")
    assert a["journal"] == "A&A" and a["tags"] == ["binaries", "rotation"] and a["date_added"] == "2020-06-30"
    assert b["title"] == "Only a title" and b["authors"] == []


def test_format_detection():
    assert bibfiles.format_of(RIS) == "ris" and bibfiles.format_of(ADS) == "bibtex"
    assert bibfiles.format_of(RIS, ".bib") == "bibtex"
    assert len(bibfiles.read_text(RIS)) == 2


def test_broken_bibtex():
    with pytest.raises(bibfiles.BibTeXError):
        bibfiles.read_bibtex("@article{key, title = {unclosed")
    assert bibfiles.read_bibtex("no entries here, just an email@example.org") == []


def test_bibtex_roundtrip():
    papers = [{"title": "Tides & winds in $M_\\odot$ stars", "authors": ["Selma E. de Mink", "N. Langer"],
               "year": 2013, "arxiv_id": "1301.00001", "primary_category": "astro-ph.SR", "doi": "10.1000/x",
               "journal_ref": "ApJ 1, 2", "abstract": "Abstract."},
              {"title": "Tides again", "authors": ["Selma de Mink"], "year": 2013, "arxiv_id": None,
               "doi": None, "journal_ref": None, "abstract": None}]
    text = bibfiles.to_bibtex(papers)
    assert "@article{mink2013tides," in text and "@misc{mink2013tides2," in text
    back = bibfiles.read_bibtex(text)
    assert back[0]["title"] == "Tides & winds in $M_\\odot$ stars"
    assert back[0]["authors"] == papers[0]["authors"] and back[0]["arxiv_id"] == "1301.00001"
    assert back[0]["doi"] == "10.1000/x" and back[1]["arxiv_id"] is None


def test_import_file_as_batch(con, tmp_path, monkeypatch):
    f = tmp_path / "my library.bib"
    f.write_text(ADS + ZOTERO)
    asked = []

    def fake_fetch(con, cfg, ids, progress=None):
        asked.extend(ids)
        for i in ids[:1]:
            db.upsert_paper(con, {"id": i, "arxiv_id": i, "title": "From arXiv", "authors": ["A"],
                                  "abstract": "Full abstract.", "origin": "arxiv"})
        return set(ids[:1])
    monkeypatch.setattr(fetch, "fetch_ids", fake_fetch)
    rep = imports.import_file(con, {}, f)
    assert rep["entries"] == 5 and rep["skipped_without_title"] == 1 and rep["in_library"] == 4
    assert rep["completed_from_arxiv"] == 1 and rep["not_found_on_arxiv"] == ["2101.00001"]
    assert asked == ["1705.01234", "2101.00001"]
    imp = con.execute("SELECT * FROM imports").fetchone()
    assert (imp["source"], imp["name"], imp["n_items"]) == ("bibtex", "my library.bib", 4)
    assert db.get_paper(con, "1705.01234")["abstract"] == "Full abstract."     # completed from arXiv
    assert db.get_paper(con, "doi:10.1146/annurev.aa.09.090171.001151")["year"] == 1971
    assert con.execute("SELECT date_added FROM library WHERE paper_id = '2101.00001'").fetchone()[0] == "2023-05-17"
    # a second import of an overlapping file is its own batch; papers are shared
    rep2 = imports.import_file(con, {}, text=RIS + "", name="extra.ris", complete=False)
    assert rep2["in_library"] == 2 and "completed_from_arxiv" not in rep2
    assert con.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 2
    assert con.execute("SELECT source FROM imports WHERE id = ?", (rep2["import_id"],)).fetchone()[0] == "ris"


def test_import_uses_known_arxiv_paper_for_doi(con):
    db.upsert_paper(con, {"id": "2001.00001", "arxiv_id": "2001.00001", "title": "T", "authors": [],
                          "doi": "10.1000/known", "origin": "arxiv"})
    imports.import_file(con, {}, text="@article{k, title={T}, doi={10.1000/KNOWN}}", name="a.bib", complete=False)
    assert con.execute("SELECT paper_id FROM library").fetchone()[0] == "2001.00001"
    assert db.get_paper(con, "doi:10.1000/known") is None


def test_escaped_braces_and_zotero_symbols():
    # Zotero writes literal braces as \{ \}: they do not open or close a field, even unpaired
    (it,) = bibfiles.read_bibtex(r"""@article{liu2019,
        title = {Geminga's {TeV} halo},
        abstract = {a level of \{10\}-14 \{erg\} \{cm\}\}-2, kT {\textasciitilde} 0.8 keV, r {\textless} 22.5,
                    costs \$5 and $x^2$},
        year = {2019}}""")
    assert it["title"] == "Geminga's TeV halo" and it["year"] == 2019
    assert it["abstract"] == "a level of 10-14 erg cm-2, kT ∼ 0.8 keV, r < 22.5, costs $5 and $x^2$"


def test_a_malformed_entry_is_skipped_and_reported():
    text = "@article{bad, title = {unclosed\n@article{good, title = {Fine}}\n@misc{also, title = {Also fine}}"
    with pytest.raises(bibfiles.BibTeXError):
        bibfiles.read_bibtex(text)
    errors = []
    assert [it["title"] for it in bibfiles.read_bibtex(text, errors)] == ["Fine", "Also fine"]
    assert errors == [("bad", "unbalanced '{' at line 1")]


def test_arxiv_id_from_arxiv_doi_and_ads_bibcode():
    items = bibfiles.read_bibtex("""
        @misc{a, title = {A}, doi = {10.48550/arXiv.2510.23814}}
        @article{b, title = {B}, url = {https://ui.adsabs.harvard.edu/abs/2025arXiv251012345B}}
        @article{c, title = {C}, doi = {10.3847/1538-4357/ab0f9e}}""")
    assert [it["arxiv_id"] for it in items] == ["2510.23814", "2510.12345", None]
