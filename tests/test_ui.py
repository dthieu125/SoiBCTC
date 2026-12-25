"""Kiểm thử logo công ty: tải, chuẩn hoá, cache và fallback (offline, mock mạng)."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from fa import ui


def _png_bytes(width: int, height: int, color=(20, 100, 200, 255), mode="RGBA", border: int = 0) -> bytes:
    im = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if border:
        inner = Image.new("RGBA", (width - 2 * border, height - 2 * border), color)
        im.paste(inner, (border, border))
    else:
        im = Image.new(mode, (width, height), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


class _Resp:
    def __init__(self, status_code: int, content: bytes):
        self.status_code = status_code
        self.content = content


class TestLogoNormalize(unittest.TestCase):
    def test_scales_down_preserving_ratio(self):
        data = ui._normalize_logo(_png_bytes(600, 200))
        self.assertIsNotNone(data)
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.size, (240, 80))

    def test_trims_transparent_border(self):
        data = ui._normalize_logo(_png_bytes(200, 100, border=40))
        self.assertIsNotNone(data)
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size, (120, 20))

    def test_rejects_placeholder_1x1(self):
        buf = io.BytesIO()
        Image.new("P", (1, 1)).save(buf, format="GIF")
        self.assertIsNone(ui._normalize_logo(buf.getvalue()))

    def test_rejects_garbage(self):
        self.assertIsNone(ui._normalize_logo(b"not an image"))


class TestFetchRealLogo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            patch.object(ui, "LOGO_DIR", root / "logos"),
            patch.object(ui, "REAL_DIR", root / "logos" / "real"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_downloads_once_then_reads_cache(self):
        raw = _png_bytes(300, 100)
        with patch.object(ui.requests, "get", return_value=_Resp(200, raw)) as get:
            first = ui.fetch_real_logo("hpg")
            second = ui.fetch_real_logo("HPG")
        self.assertIsNotNone(first)
        self.assertEqual(first, second)
        self.assertEqual(get.call_count, 1)
        self.assertIn("HPG", get.call_args.args[0])
        self.assertTrue((ui.REAL_DIR / "HPG.png").is_file())

    def test_404_caches_missing_and_returns_none(self):
        with patch.object(ui.requests, "get", return_value=_Resp(404, b"")) as get:
            self.assertIsNone(ui.fetch_real_logo("ZZZ"))
            self.assertIsNone(ui.fetch_real_logo("ZZZ"))
        self.assertEqual(get.call_count, 1)
        self.assertTrue((ui.REAL_DIR / "ZZZ.missing").is_file())

    def test_network_error_returns_none_and_falls_back(self):
        with patch.object(ui.requests, "get", side_effect=ui.requests.ConnectionError("offline")):
            self.assertIsNone(ui.fetch_real_logo("FPT"))

    def test_placeholder_response_returns_none(self):
        buf = io.BytesIO()
        Image.new("P", (1, 1)).save(buf, format="GIF")
        with patch.object(ui.requests, "get", return_value=_Resp(200, buf.getvalue())):
            self.assertIsNone(ui.fetch_real_logo("NOPE"))


class TestRenderLogo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            patch.object(ui, "LOGO_DIR", root / "logos"),
            patch.object(ui, "REAL_DIR", root / "logos" / "real"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_renders_real_logo_in_slot(self):
        raw = _png_bytes(300, 100)
        with patch.object(ui, "fetch_real_logo", return_value=raw), \
                patch.object(ui.st, "markdown") as md:
            ui.render_logo("HPG", 74)
        html = md.call_args.args[0]
        self.assertIn("logo-slot", html)
        self.assertIn("logo-frame", html)
        self.assertIn("logo-real", html)
        self.assertIn("--logo-h:74px", html)
        self.assertIn("--logo-w:133px", html)
        self.assertIn("data:image/png;base64,", html)

    def test_falls_back_to_initials_avatar(self):
        with patch.object(ui, "fetch_real_logo", return_value=None), \
                patch.object(ui.st, "markdown") as md:
            ui.render_logo("HPG", 48)
        html = md.call_args.args[0]
        self.assertIn("logo-initials", html)
        self.assertNotIn("logo-frame", html)
        b64 = html.split("data:image/svg+xml;base64,", 1)[1].split('"', 1)[0]
        self.assertIn("HPG", base64.b64decode(b64).decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
