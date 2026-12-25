# -*- coding: utf-8 -*-
"""Kiểm thử tầng tải dữ liệu với API bị MÔ PHỎNG (không gọi ra mạng)."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.data_source import (
    DataSourceError,
    _quarter_rows,
    fetch_company_info,
    fetch_statements,
    strip_accents,
    search_companies,
    Company,
)


class TestStripAccents(unittest.TestCase):
    def test_bo_dau(self):
        self.assertEqual(strip_accents("Hòa Phát"), "Hoa Phat")
        self.assertEqual(strip_accents("Đồng"), "Dong")


class TestSearch(unittest.TestCase):
    def test_ma_va_ten(self):
        cos = [Company("FPT", "Công ty Cổ phần FPT", "FPT Corp", "HSX"),
               Company("HPG", "Công ty Cổ phần Thép Hòa Phát", "Hoa Phat Steel", "HNX")]
        self.assertEqual(search_companies("fpt", cos)[0].symbol, "FPT")
        self.assertIn(search_companies("hoa phat thep", cos)[0].symbol, ("HPG", "FPT"))
        self.assertEqual(search_companies("  ", cos), [])


class TestQuarterRows(unittest.TestCase):
    def test_loc_va_xep(self):
        rows = [{"yearReport": 2023, "lengthReport": 2},
                {"yearReport": 2023, "lengthReport": 1},
                {"yearReport": 2023, "lengthReport": 0},   # cả năm -> bỏ
                {"yearReport": 2022, "lengthReport": 4}]
        out = _quarter_rows({"quarters": rows})
        self.assertEqual([(r["yearReport"], r["lengthReport"]) for r in out],
                         [(2022, 4), (2023, 1), (2023, 2)])


class MockedFetch(unittest.TestCase):
    """Thay _get_json để phản hồi từ API được mô phỏng, kiểm tra cả cấu trúc lạ."""

    def _payload(self, data=None, successful=True):
        return {"successful": successful, "data": {} if data is None else data}

    def test_cau_truc_bat_thuong_quaters(self):
        """data có phần 'quarters' bị thay bằng khóa khác -> lỗi rõ ràng nêu cấu trúc API."""
        payloads = {
            # section income/balance/cashflow đều trảAutoresizing cấu trúc sai
        }

        def fake_get(url, params, ttl, force=False, headers=None, body=None):
            if "financial-statement/metrics" in url and not params:
                return self._payload([])
            if "financial-statement" in url:
                return self._payload({"no_quarters_here": []})  # cấu trúc bị đổi
            return self._payload({})

        with patch("fa.data_source._get_json", side_effect=fake_get):
            with self.assertRaises(DataSourceError) as ctx:
                fetch_statements("SYN", 8)
        self.assertIn("cấu trúc", str(ctx.exception))

    def test_ok(self):
        """Kịch bản phản hồi chuẩn: tính được periods (không crash)."""

        def fake_get(url, params, ttl, force=False, headers=None, body=None):
            if "financial-statement/metrics" in url and not params:
                return self._payload([])
            if "financial-statement" in url:
                section = (params or {}).get("section", "INCOME_STATEMENT")
                q = 12 if section == "INCOME_STATEMENT" else 4
                data = {"quarters": [{"yearReport": 2023, "lengthReport": q // 4 if q == 12 else 1,
                                      "publicDate": "2023-07-30"}] * 1}
                return self._payload(data)
            return self._payload({})

        with patch("fa.data_source._get_json", side_effect=fake_get):
            out = fetch_statements("SYN", 8)
        self.assertEqual(len(out), 3)
        self.assertEqual(out["income"].periods[0].year, 2023)

    def test_company_info_bo_qua_loi_hinh(self):
        def fake_get(url, params, ttl, force=False, headers=None, body=None):
            if "/company/SYN" in url and "statistics" not in url:
                return self._payload({"viOrganName": "Cty SYN", "comTypeCode": "NH",
                                      "currentPrice": 12345.0, "icbCodeLv2": "9500"})
            return self._payload([])

        with patch("fa.data_source._get_json", side_effect=fake_get):
            info = fetch_company_info("SYN")
        self.assertEqual(info.name, "Cty SYN")
        self.assertEqual(info.type_code, "NH")
        self.assertEqual(info.price, 12345.0)


if __name__ == "__main__":
    unittest.main()
