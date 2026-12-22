# -*- coding: utf-8 -*-
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import vector_clock as vc


class TestVectorClock(unittest.TestCase):
    def test_compare_equal(self):
        self.assertEqual(vc.compare([1, 2, 3], [1, 2, 3]), "equal")

    def test_compare_a_before_b(self):
        # a 所有分量 <= b 且至少一个 < → a 是旧版本
        self.assertEqual(vc.compare([1, 0, 0], [1, 1, 0]), "a_before_b")
        self.assertEqual(vc.compare([0, 0, 0], [2, 3, 1]), "a_before_b")

    def test_compare_b_before_a(self):
        self.assertEqual(vc.compare([2, 2, 2], [1, 2, 2]), "b_before_a")

    def test_compare_concurrent(self):
        # N1 分量 a 大、N2 分量 b 大 → 互不小于 → 并发
        self.assertEqual(vc.compare([2, 0, 0], [0, 1, 0]), "concurrent")
        self.assertEqual(vc.compare([1, 0, 1], [0, 1, 0]), "concurrent")

    def test_increment(self):
        v = [1, 0, 0]
        self.assertEqual(vc.increment(v, "N2"), [1, 1, 0])
        self.assertEqual(vc.increment(v, "N1"), [2, 0, 0])
        # 不修改入参
        self.assertEqual(v, [1, 0, 0])

    def test_merge_max(self):
        self.assertEqual(vc.merge_max([1, 2, 0], [0, 2, 3]), [1, 2, 3])

    def test_two_state_not_confused_with_three(self):
        # 重点：完全相等不能被判成并发，否则重复消息会反复合并
        self.assertNotEqual(vc.compare([5, 5, 5], [5, 5, 5]), "concurrent")


if __name__ == "__main__":
    unittest.main()
