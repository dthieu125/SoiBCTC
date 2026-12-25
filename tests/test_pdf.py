# -*- coding: utf-8 -*-
"""Kiểm thử tạo PDF (offline, chỉ dùng phông hệ thống)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.analysis import analyze
from fa.pdf_export import PDFError, build_pdf
from tests.util import make_dataset


class TestPDF(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = make_dataset()
        cls.an = analyze(cls.ds)

    def test_pdf_hop_le(self):
        try:
            data = build_pdf(self.ds, self.an)
        except PDFError as exc:
            self.skipTest(str(exc))  # máy không có phông Windows -> bỏ qua, không tính là hỏng
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertGreater(len(data), 10_000)  # có nội dung thật chứ không phải bản rỗng


if __name__ == "__main__":
    unittest.main()
