# -*- coding: utf-8 -*-
"""Kiểm thử so sánh cùng ngành và so sánh nhiều mã (offline)."""

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.compare import comparison_table  # noqa: F401
from fa.data_source import CompanyInfo
from fa.metrics import build_dataset
from fa.peers import compare_with_peers, peer_metrics
from tests.util import make_dataset


class TestPeers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Bảng chỉ số TTM của 8 công ty (cột mã của nguồn), giá trị đã dùng đơn vị gốc (tỷ lệ nhỏ)
        data = {
            "roe": [0.30, 0.10, 0.12, 0.08, 0.14, 0.20, 0.05, 0.16],   # công ty: 0.30
            "roa": [0.08, 0.05, 0.06, 0.04, 0.07, 0.06, 0.03, 0.05],
            "grossMargin": [0.40, 0.20, 0.25, 0.22, 0.28, 0.30, 0.18, 0.26],
            "afterTaxProfitMargin": [0.12, 0.05, 0.07, 0.04, 0.08, 0.09, 0.03, 0.06],
            "debtToEquity": [0.50, 1.20, 1.00, 1.50, 0.90, 1.10, 2.00, 1.00],  # thấp tốt
            "currentRatio": [2.0, 1.2, 1.5, 1.1, 1.6, 1.3, 0.9, 1.4],
            "pe": [10.0, 15.0, 12.0, 18.0, 13.0, 11.0, 16.0, 12.0],
            "pb": [1.0, 2.0, 1.5, 2.5, 1.8, 1.2, 2.2, 1.6],
        }
        cls.peers = pd.DataFrame(data)
        cls.company = pd.Series({
            "roe": 0.30, "roa": 0.08, "grossMargin": 0.40, "afterTaxProfitMargin": 0.12,
            "debtToEquity": 0.50, "currentRatio": 2.0, "pe": 10.0, "pb": 1.0,
        })

    def test_khung_bang(self):
        tbl = compare_with_peers(self.company, self.peers, "normal")
        self.assertEqual(set(tbl.columns) - {"_term"}, {"Chỉ số", "Công ty", "Trung vị ngành", "Khoảng phổ biến (25%-75%)", "Vị trí", "Nhận xét"})
        self.assertTrue(len(tbl) >= 6)

    def test_xep_hang_roe_caoh_groups(self):
        tbl = compare_with_peers(self.company, self.peers, "normal")
        roe_row = tbl[tbl["Chỉ số"].str.contains("ROE", na=False)].iloc[0]
        self.assertIn("Tốt hơn", roe_row["Vị trí"])
        self.assertEqual(roe_row["Nhận xét"], "Nổi trội")

    def test_no_thap_la_tot(self):
        """Nợ/vốn 0.5 là thấp nhất nhóm -> 'Tốt hơn'."""
        tbl = compare_with_peers(self.company, self.peers, "normal")
        de = tbl[tbl["Chỉ số"].str.contains("Nợ phải trả", na=False)].iloc[0]
        self.assertIn("Tốt hơn", de["Vị trí"])

    def test_loai_bo_pe_am(self):
        row = self.company.copy()
        row["pe"] = -5.0
        tbl = compare_with_peers(row, self.peers, "normal")
        self.assertFalse(tbl["Chỉ số"].str.contains("P/E").any())

    def test_danh_sach_chi_so_for_each_kind(self):
        self.assertTrue(any(m.column == "netInterestMargin" for m in peer_metrics("bank")))
        self.assertTrue(any(m.column == "currentRatio" for m in peer_metrics("normal")))


class TestComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        x = make_dataset("XCO")
        y = make_dataset("YCO")
        y.info.market_cap = 800e9
        cls.x, cls.y = x, y

    def test_bang_so_sanh(self):
        tbl = comparison_table([self.x, self.y])
        # 2 cột là mã, các dòng là chỉ tiêu: Loại hình, vốn hóa, ..., P/B
        self.assertEqual(list(tbl.columns), ["XCO", "YCO"])
        self.assertTrue(len(tbl) >= 12)
        # doanh thu phẳng bằng nhau -> không dán nhãn 'tốt nhất'
        rev_row = tbl[tbl.index.str.contains("Doanh thu", na=False)].iloc[0]
        self.assertIn("1,00 nghìn tỷ đồng", rev_row["XCO"])
        self.assertNotIn("tốt nhất", rev_row["XCO"])

    def test_chung_ma_khac_gia_tri(self):
        tbl = comparison_table([self.x, self.y])
        cap_row = tbl[tbl.index.str.contains("Vốn hóa", na=False)].iloc[0]
        self.assertIn("800,0 tỷ đồng", cap_row["YCO"])


if __name__ == "__main__":
    unittest.main()
