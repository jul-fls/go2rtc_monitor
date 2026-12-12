"""Guard the manifest ordering required by Hassfest, including release rewrites."""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def assert_manifest_order(manifest):
    keys = list(manifest)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def test_manifest_order():
    manifest = json.loads((ROOT / "custom_components/go2rtc_monitor/manifest.json").read_text())
    assert_manifest_order(manifest)


def test_release_rewrite_preserves_hassfest_order(tmp_path, monkeypatch):
    path = tmp_path / "custom_components/go2rtc_monitor/manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"version": "0.1.0", "name": "go2rtc Monitor", "domain": "go2rtc_monitor"})
    )
    spec = importlib.util.spec_from_file_location(
        "prepare_release_test", ROOT / "scripts/prepare_release.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "__file__", str(tmp_path / "scripts/prepare_release.py"))
    monkeypatch.setattr(
        sys,
        "argv",
        ["prepare_release.py", "--repository", "example/monitor", "--codeowner", "example"],
    )
    module.main()
    manifest = json.loads(path.read_text())
    assert_manifest_order(manifest)
    assert manifest["codeowners"] == ["@example"]
