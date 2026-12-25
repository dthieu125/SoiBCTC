# -*- coding: utf-8 -*-
"""Chạy app.py bằng Streamlit AppTest như một phiên thật (không mở trình duyệt, không gọi mạng ngoài)."""

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app.py"
sys.path.insert(0, str(APP.parent))


class TestAppBoots(unittest.TestCase):
    def test_trang_chinh_khong_loi(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(APP), default_timeout=120)
        at.run()
        self.assertFalse(at.exception, str(at.exception[0].value if at.exception else ""))
        # phần hướng dẫn sử dụng phải xuất hiện khi chưa phân tích mã nào
        self.assertTrue(at.markdown)
        self.assertFalse(at.error, at.error[0].value if at.error else "")


if __name__ == "__main__":
    unittest.main()
