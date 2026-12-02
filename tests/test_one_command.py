"""The one-command setup stops with instructions, not a traceback, when no route reaches the evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FetchFallbackTest(unittest.TestCase):
    def setUp(self):
        self.fetch = load("fetch_data")
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.fetch.ROOT = self.root
        payload = b"pinned bytes\n"
        self.member = {"path": "data/final/example.txt", "sha256": hashlib.sha256(payload).hexdigest()}
        self.assets = self.root / "assets"
        self.assets.mkdir()
        with zipfile.ZipFile(self.assets / "bundle.zip", "w") as archive:
            archive.writestr(self.member["path"], payload)
        digest = hashlib.sha256((self.assets / "bundle.zip").read_bytes()).hexdigest()
        self.bundle = {"name": "example", "asset": "bundle.zip", "sha256": digest, "files": [self.member]}
        self.manifest = {"repository": "owner/repo", "release_tag": "v0"}

    def tearDown(self):
        self.directory.cleanup()

    def test_missing_asset_folder_is_reported(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaises(self.fetch.AssetUnavailable):
            self.fetch.fetch(self.bundle, self.manifest, empty)

    def test_every_route_failing_gives_instructions(self):
        refused = urllib.error.HTTPError("https://github.com/x", 404, "Not Found", None, None)
        with mock.patch.object(self.fetch.shutil, "which", return_value=None), \
                mock.patch.object(self.fetch.urllib.request, "urlopen", side_effect=refused):
            with self.assertRaises(self.fetch.AssetUnavailable) as caught:
                self.fetch.fetch(self.bundle, self.manifest)
        message = str(caught.exception)
        for hint in ("gh auth login", "--from-dir", ".cache/downloads", "404"):
            self.assertIn(hint, message)
        self.assertFalse((self.root / "data/final/example.txt").exists())

    def test_asset_folder_restores_hash_checked_member(self):
        self.fetch.fetch(self.bundle, self.manifest, self.assets)
        restored = self.root / self.member["path"]
        self.assertEqual(hashlib.sha256(restored.read_bytes()).hexdigest(), self.member["sha256"])

    def test_cli_exit_code_and_message(self):
        manifest = {**self.manifest, "bundles": [{**self.bundle, "group": "evidence"}]}
        (self.root / "data").mkdir(exist_ok=True)
        (self.root / "data/manifest.json").write_text(json.dumps(manifest))
        script = self.root / "scripts" / "fetch_data.py"
        script.parent.mkdir()
        script.write_bytes((ROOT / "scripts" / "fetch_data.py").read_bytes())
        empty = self.root / "empty"
        empty.mkdir()
        result = subprocess.run([sys.executable, str(script), "--from-dir", str(empty)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, self.fetch.UNAVAILABLE_EXIT)
        self.assertIn("bundle.zip", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class LabScriptTest(unittest.TestCase):
    def test_exit_codes_agree(self):
        self.assertEqual(load("lab").UNAVAILABLE_EXIT, load("fetch_data").UNAVAILABLE_EXIT)

    def test_receipt_has_twelve_cells(self):
        lab = load("lab")
        cells = json.loads((ROOT / lab.RECEIPT).read_text())["counts_at_80_percent"]
        self.assertEqual(len({(cell["city"], cell["minute"]) for cell in cells}), 12)


if __name__ == "__main__":
    unittest.main()
