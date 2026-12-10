"""The installers' metadata agrees with the package."""
import sys

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib
from pathlib import Path

import zenith_papers

ROOT = Path(__file__).resolve().parents[1]


def test_briefcase_version_is_the_package_version():
    bc = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["briefcase"]
    # During development the package is X.Y.Z.devN; at a release both are X.Y.Z.
    assert zenith_papers.__version__.split(".dev")[0] == bc["version"]


def test_briefcase_requires_the_package_dependencies():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    deps = {d.split(";")[0].strip() for d in meta["project"]["dependencies"]}
    app = meta["tool"]["briefcase"]["app"]["zenith-papers"]
    have = {d.split(";")[0].strip() for d in app["requires"] + app["windows"]["requires"]}
    assert {d for d in deps if not d.startswith("tzdata")} <= have and "tzdata" in have
