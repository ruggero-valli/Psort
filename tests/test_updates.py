"""The update check: which GitHub release counts as newer."""
from zenith_papers import updates

REL = [{"tag_name": "models-1", "html_url": "m"},
       {"tag_name": "v0.2.0", "html_url": "u2", "prerelease": True},
       {"tag_name": "v0.1.1", "html_url": "u11"},
       {"tag_name": "v0.1.0", "html_url": "u10"},
       {"tag_name": "v0.3.0", "html_url": "u3", "draft": True}]


def test_parse():
    assert updates.parse("0.1.0.dev0") < updates.parse("0.1.0") < updates.parse("v0.1.1") < updates.parse("0.10.0")
    assert updates.parse("models-1") is None


def test_newer_release(monkeypatch):
    monkeypatch.setattr(updates, "_releases", lambda: REL)
    assert updates.newer_release("0.1.0") == {"version": "0.1.1", "url": "u11"}
    assert updates.newer_release("0.1.1.dev0") == {"version": "0.1.1", "url": "u11"}
    assert updates.newer_release("0.1.1") is None
    assert updates.newer_release("0.2.0") is None
    monkeypatch.setattr(updates, "_releases", lambda: None)               # offline
    assert updates.newer_release("0.1.0") is None
