# -*- coding: utf-8 -*-
"""Kiểm thử từ điển, ví dụ từng thuật ngữ, quiz và bài học 5 bước (offline)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fa.examples import term_example
from fa.glossary import QUICK_GUIDE, RELATED, TERMS
from fa.lessons import guided_steps, lesson_intro
from fa.metrics import Dataset  # noqa: F401
from fa.quiz import Question, build_quiz
from tests.util import make_dataset


class TestGlossaryData(unittest.TestCase):
    def test_key_doc_nhat(self):
        keys = [t.key for t in TERMS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(len(TERMS) > 40)

    def test_related_hien_thong(self):
        for k, related in RELATED.items():
            self.assertIn(k, {t.key for t in TERMS}, f"khóa gốc không tồn tại: {k}")
            for r in related:
                self.assertIn(r, {t.key for t in TERMS}, f"liên kết hỏng: {k} -> {r}")

    def test_quick_guide_6_buoc(self):
        self.assertEqual(len(QUICK_GUIDE), 6)


class TestExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = make_dataset()

    def test_vo_so_lieu_cong_ty(self):
        ex = term_example(self.ds, "roe")
        self.assertIn("Ví dụ với SYN", ex)
        self.assertIn("vốn cổ đông", ex)
        self.assertIn("10", ex)  # ROE của mẫu là 10%

    def test_doanh_thu_va_ln(self):
        self.assertIn("1,00 nghìn tỷ đồng", term_example(self.ds, "revenue"))
        self.assertIn("100,0 tỷ đồng", term_example(self.ds, "net_profit"))

    def test_khong_co_du_lieu_tra_chuoi_rong(self):
        self.assertEqual(term_example(self.ds, "npl"), "")  # mã DN thường không có NPL
        self.assertEqual(term_example(self.ds, "margin_loans"), "")


class TestQuiz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = make_dataset()
        cls.qs = build_quiz(cls.ds)

    def test_co_cau_hoi(self):
        self.assertTrue(2 <= len(self.qs) <= 10)

    def test_dap_an_hop_le(self):
        for q in self.qs:
            self.assertIsInstance(q, Question)
            self.assertTrue(0 <= q.answer < len(q.options))
            self.assertTrue(q.text and q.explain and q.term)

    def test_xac_dinh_lap_lai(self):
        """Cùng công ty/ kỳ -> thứ tự đáp án không đổi (dùng seed cố định)."""
        again = build_quiz(self.ds)
        self.assertEqual([q.options for q in self.qs], [q.options for q in again])

    def test_cau_lai_lo_sai(self):
        ds = make_dataset(profit=[-100e9] * 12)
        qs = build_quiz(ds)
        first = qs[0]
        self.assertIn("LỖ".lower() or "LỖ", first.options[0].lower() + first.options[1].lower())


class TestLessons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = make_dataset()
        cls.steps = guided_steps(cls.ds)

    def test_dung_5_buoc(self):
        self.assertEqual(len(self.steps), 5)
        for i, s in enumerate(self.steps):
            self.assertTrue(s.title.startswith(f"Bước {i + 1}"), s.title)
            self.assertTrue(s.lesson, "thiếu nội dung bài học")
            self.assertTrue(s.observation, "thiếu nhận xét trên số liệu thật")
            self.assertIn(s.level, ("good", "ok", "warn", "bad", "info", "na"))

    def test_bai_hoc_ngan_hang(self):
        """Bài học tĩnh của ngân hàng: bước 4-5 đổi thành nội dung riêng cho NH."""
        self.assertIn("(ngân hàng)", lesson_intro("bank")[3][0])
        self.assertIn("Nợ xấu", lesson_intro("bank")[3][1])
        self.assertIn("(ngân hàng)", lesson_intro("bank")[4][0])

    def test_kha_quan_duoc_dung_khi_lai(self):
        """Công ty phẳng lãi: bước 1 sẽ 'good'."""
        self.assertEqual(self.steps[0].level, "good")


if __name__ == "__main__":
    unittest.main()
