"""Packaging checks for the OpenRod 67 display rod."""
import base64
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

APP = Path(__file__).resolve().parents[1] / "examples" / "appearance"


class DisplayRodTests(unittest.TestCase):
    def test_model_is_self_contained(self):
        data = (APP / "low-vis.glb").read_bytes()
        tag, version, size, length, kind = struct.unpack_from("<4sIII4s", data)
        self.assertEqual((tag, version, size, kind), (b"glTF", 2, len(data), b"JSON"))
        model = json.loads(data[20:20 + length])
        self.assertEqual(len(model["buffers"]), 1)
        self.assertNotIn("uri", model["buffers"][0])
        self.assertEqual(len(model["images"]), 5)
        for image in model["images"]:
            self.assertNotIn("uri", image)
            self.assertEqual(image["mimeType"], "image/png")
            view = model["bufferViews"][image["bufferView"]]
            self.assertEqual(view["buffer"], 0)
            self.assertGreater(view["byteLength"], 0)

    def test_offline_model_matches_workbench(self):
        with TemporaryDirectory() as directory:
            out = Path(directory) / "preview.html"
            for flags in ([], ["--low-vis"]):
                with self.subTest(flags=flags):
                    subprocess.run([sys.executable, str(APP / "build.py"), str(out), *flags],
                                   check=True, capture_output=True)
                    html = out.read_text(encoding="utf-8")
                    self.assertEqual('<body data-preview="low-vis">' in html, bool(flags))
                    encoded = re.findall(r'<script id="low-vis-src" type="text/plain">([^<]+)</script>', html)
                    self.assertEqual(len(encoded), 1)
                    self.assertEqual(base64.b64decode(encoded[0], validate=True),
                                     (APP / "low-vis.glb").read_bytes())
