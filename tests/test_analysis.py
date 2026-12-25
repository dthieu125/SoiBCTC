# -*- coding: utf-8 -*-
"""Kiểm thử nhận định và chấm điểm (không cần mạng)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.analysis import analyze
from tests.util import make_dataset


class TestAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.an = analyze(make_dataset())  # công ty mẫu lãi đều 10% doanh thu

    def test_headline_lai(self):
        self.assertIn("đang có lãi", self.an.headline)
        self.assertIn("SYN", self.an.headline)

    def test_diem_tot_voi_cong_ty_khoe(self):
        """Công ty phẳng lãi 10%, ROE 10%, dòng tiền dương -> điểm ở mức trở lên."""
        self.assertIsNotNone(self.an.score)
        self.assertGreaterEqual(self.an.score, 20)
        self.assertLessEqual(self.an.score, 100)

    def test_cac_muc_goc(self):
        self.assertTrue(any(t == "Công ty đang lãi hay lỗ?" for t, f in self.an.sections if f))
        self.assertEqual(len(self.an.strengths) > 0 or len(self.an.risks) > 0, True)

    def test_luong_ke_hoach(self):
        """Nhóm điểm phải có ít nhất 1 nhóm và trong các nhóm có ngưỡng xấu/tốt."""
        self.assertTrue(self.an.pillar_detail)
        for name, comps in self.an.pillar_detail.items():
            for c in comps:
                self.assertTrue(c.good != c.bad)

    def test_dien_mau_cong_ty_lo(self):
        """Công ty lỗ 4 quý gần nhất: trần điểm 40, mức nên cảnh báo."""
        ds = make_dataset(profit=[-100e9] * 12)
        an = analyze(ds)
        self.assertIsNotNone(an.score)
        self.assertLessEqual(an.score, 40)
        self.assertTrue(any("bị lỗ" in n or "đang bị lỗ" in n for n in an.caveats) or
                        any("lỗ" in n for n in (r for _, fs in an.sections for r in [f.text for f in fs])))

    def test_diem_chu(self):
        """2 quý lỗ trong 4 quý gần nhất -> trần 55."""
        ds = make_dataset(profit=[100e9] * 10 + [-50e9, -50e9])
        an = analyze(ds)
        self.assertIsNotNone(an.score)
        self.assertLessEqual(an.score, 55)


if __name__ == "__main__":
    unittest.main()
