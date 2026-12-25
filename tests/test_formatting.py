# -*- coding: utf-8 -*-
"""Kiểm thử các hàm định dạng số kiểu Việt Nam (run offline, không cần mạng)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.formatting import change_text, money, pct, times, vn


class TestFormatting(unittest.TestCase):
    def test_vn_dau_phan_cach(self):
        self.assertEqual(vn(1234567.89, 1), "1.234.567,9")

    def test_vn_nan(self):
        self.assertEqual(vn(float("nan")), "n/a")

    def test_money_ty(self):
        self.assertEqual(money(1.234e9), "1,2 tỷ đồng")
        self.assertEqual(money(2.5e12), "2,50 nghìn tỷ đồng")

    def test_money_am_va_dong(self):
        self.assertEqual(money(-2.5e12), "-2,50 nghìn tỷ đồng")
        self.assertEqual(money(1500.0), "1.500 đồng")

    def test_pct_times(self):
        self.assertEqual(pct(12.34, 1), "12,3%")
        self.assertEqual(times(2.5), "2,50 lần")

    def test_change_text(self):
        self.assertEqual(change_text(12.3), "tăng 12,3%")
        self.assertEqual(change_text(-5.0), "giảm 5,0%")
        self.assertEqual(change_text(350), "tăng gấp 4,5 lần")
        self.assertEqual(change_text(float("nan")), "chưa so sánh được")


if __name__ == "__main__":
    unittest.main()
