"""catalog/catalog.json and catalog/examples.json are each a source's answer (decentai docs/6-api/13-agents.md): they
offer every agent at its directory's version and manifest, and name packages that are the bytes they say, each a zip
with manifest.json and app/ at its top, which the api node's check passes."""

import hashlib
import json
import zipfile

import pytest

from tests.engine import manifest_check
from tests.harness import REPOSITORY, ROOT

CATALOG = REPOSITORY / "catalog"
EXAMPLES = {"note", "applications", "connection_check"}
FOLDERS = sorted(path for path in ROOT.iterdir() if (path / "manifest.json").is_file())


def manifest(folder):
    return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))


def test_the_catalog_offers_every_agent_as_its_directory_says():
    if not (CATALOG / "catalog.json").is_file():
        pytest.skip("the catalog isn't built: publish/build.sh")
    check, _ = manifest_check()
    offered = {}
    for name, examples in (("catalog.json", False), ("examples.json", True)):
        catalog = json.loads((CATALOG / name).read_text(encoding="utf-8"))
        assert catalog["schema"] == "decentai-v1" and len(catalog["agents"]) <= 1000
        assert len((CATALOG / name).read_bytes()) <= 8 * 1024 * 1024
        ids = {entry["manifest"]["agent_id"] for entry in catalog["agents"]}
        # The examples show how an agent is made; the catalog people browse offers the agents they use.
        assert (ids == EXAMPLES) if examples else not ids & EXAMPLES, name
        offered.update({entry["manifest"]["agent_id"]: entry for entry in catalog["agents"]})
    assert sorted(offered) == [folder.name for folder in FOLDERS]
    for folder in FOLDERS:
        entry = offered[folder.name]
        assert entry["manifest"] == manifest(folder)
        assert set(entry["packages"]) == {"x86_64", "arm64"}
        assert len(entry.get("readme", "").encode()) <= 64 * 1024
        for file in [*entry["packages"].values(), *([entry["samples"]] if "samples" in entry else [])]:
            body = (CATALOG / file["url"]).read_bytes()
            assert (len(body), "sha256:" + hashlib.sha256(body).hexdigest()) == (file["size"], file["digest"])
        for package in entry["packages"].values():
            with zipfile.ZipFile(CATALOG / package["url"]) as unpacked:
                tops = {name.split("/")[0] for name in unpacked.namelist()}
                assert tops == {"manifest.json", "app"}, tops
                assert json.loads(unpacked.read("manifest.json")) == entry["manifest"]
                assert check.read(unpacked.read("manifest.json")) == entry["manifest"]
                assert "app/start.py" in unpacked.namelist()
