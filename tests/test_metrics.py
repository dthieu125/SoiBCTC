# -*- coding: utf-8 -*-
"""Kiểm thử tính chỉ số trên công ty mẫu phẳng, ổn định (không cần mạng)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.util import make_dataset, make_periods


class TestMetrics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = make_dataset()  # 12 quý đều: doanh thu 1000 tỷ, lãi 100 tỷ

    def test_goc_quy(self):
        """Số tiền gốc giữ nguyên đơn vị đồng."""
        self.assertAlmostEqual(self.ds.vnd("revenue"), 1000e9)
        self.assertAlmostEqual(self.ds.vnd("net_profit"), 100e9)

    def test_doanh_thu_so_cung_ky(self):
        """Số phẳng -> tăng trưởng 0."""
        self.assertAlmostEqual(self.ds.get("revenue_yoy"), 0.0, places=6)

    def test_roe_ttm_40(self):
        """ROE = lãi 4 quý 400 tỷ / vốn bq 1000 tỷ = 40% (lãi là theo quý)."""
        self.assertAlmostEqual(self.ds.get("roe_ttm"), 40.0, places=6)

    def test_roa_ttm_20(self):
        """ROA = lãi 4 quý 400 tỷ / tài sản bq 2000 tỷ = 20%."""
        self.assertAlmostEqual(self.ds.get("roa_ttm"), 20.0, places=6)

    def test_bienc_rong_10(self):  # noqa: N802
        self.assertAlmostEqual(self.ds.get("net_margin"), 10.0, places=6)
        self.assertAlmostEqual(self.ds.get("gross_margin"), 30.0, places=6)

    def test_du_phong(self):
        # Nợ phải trả 1000 tỷ / vốn 1000 tỷ = 1.0 lần
        self.assertAlmostEqual(self.ds.get("debt_to_equity"), 1.0, places=6)
        # Hệ số hiện hành: (200+150+150) / (300+150) = 500/450
        self.assertAlmostEqual(self.ds.get("current_ratio"), 500 / 450, places=6)

    def test_no_vay_rong_am(self):
        """Nợ vay 600 tỷ - tiền 200 tỷ = 400 tỷ (ròng nợ vay, đơn vị tỷ)."""
        self.assertAlmostEqual(self.ds.get("net_debt"), 400.0, places=6)

    def test_cfo_to_np_ttm(self):
        """CFO mỗi quý = 102 tỷ, lãi mỗi quý 100 tỷ -> 1,02 đồng tiền cho 1 đồng lãi."""
        self.assertAlmostEqual(self.ds.get("cfo_to_np_ttm"), (100e9 * 1.02) * 4 / (100e9 * 4), places=6)

    def test_chu_ky_tien_mat(self):
        # DSO = 150/1000*90 = 13,5; DIO = 150/700*90 = 19,3; DPO = 150/700*90
        dso = self.ds.get("dso")
        self.assertAlmostEqual(dso, 13.5, places=6)
        ccc = self.ds.get("ccc")
        self.assertAlmostEqual(ccc, dso + self.ds.get("dio") - self.ds.get("dpo"), places=6)

    def test_ttien_tu_do(self):
        """FCF quý = cfo + capex (số âm) = 102 - 150 = -48 tỷ."""
        self.assertAlmostEqual(self.ds.get("fcf"), (100e9 * 1.02 - 150e9) / 1e9, places=6)

    def test_coo_tang_10_phan_tram(self):
        ds = make_dataset(revenue=[1000e9 + 50e9 * (i // 4) for i in range(12)])
        self.assertAlmostEqual(ds.get("revenue_yoy"), 4.761904761904767, places=6)

    def test_ghi_chu_chat_luong(self):
        ds_ok = make_dataset()
        self.assertEqual(ds_ok.quality_notes, [])
        # Doanh thu giảm sâu 35% quý mới nhất so cùng kỳ -> cảnh báo biến động
        m = make_dataset(n=12, revenue=[1000e9] * 11 + [650e9])
        self.assertTrue(any("biến động" in n for n in m.quality_notes))
        # Tài sản lệch với nợ + vốn > 2%
        periods = make_periods(8)
        from tests.util import make_info, make_normal_statements, make_ratio_frame
        from fa.metrics import build_dataset
        sts = make_normal_statements(periods)
        sts["balance"].values["bsa53"][-1] = 2100e9  # tài sản lớn hơn nợ + vốn 100 tỷ (5%)
        ds2 = build_dataset("SYN2", make_info("SYN2"), sts, make_ratio_frame(periods), 8)
        self.assertTrue(any("lệch" in n for n in ds2.quality_notes))

    def test_ngan_hang_can_do(self):
        ds = make_dataset()
        self.assertEqual(ds.kind, "normal")


if __name__ == "__main__":
    unittest.main()
