# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import crdt
import storage
import vector_clock as vc


def _state(vc_, items, tomb):
    return {"version_vector": list(vc_), "items": dict(items), "tombstone": list(tomb)}


class TestCRDT(unittest.TestCase):
    def test_add_and_visible(self):
        st = crdt.new_state()
        u1 = crdt.add(st, "milk")
        u2 = crdt.add(st, "bread")
        self.assertEqual(crdt.visible_names(st), {"milk", "bread"})
        self.assertIn(u1, st["items"])
        self.assertIn(u2, st["items"])

    def test_remove_only_hides(self):
        st = crdt.new_state()
        u1 = crdt.add(st, "milk")
        crdt.remove(st, "milk")
        self.assertEqual(crdt.visible_names(st), set())
        self.assertIn(u1, st["tombstone"])      # 物理没删，只是进了 tombstone

    def test_merge_commutative(self):
        a = _state([1, 0, 0], {"u1": "milk"}, [])
        b = _state([0, 1, 0], {"u2": "bread"}, [])
        m1 = crdt.merge(a, b)
        m2 = crdt.merge(b, a)
        self.assertEqual(m1["items"], m2["items"])
        self.assertEqual(sorted(m1["tombstone"]), sorted(m2["tombstone"]))
        self.assertEqual(m1["version_vector"], m2["version_vector"])

    def test_merge_associative(self):
        a = _state([1, 0, 0], {"u1": "milk"}, [])
        b = _state([0, 1, 0], {"u2": "bread"}, [])
        c = _state([0, 0, 1], {"u3": "apple"}, [])
        left = crdt.merge(crdt.merge(a, b), c)
        right = crdt.merge(a, crdt.merge(b, c))
        self.assertEqual(left["items"], right["items"])
        self.assertEqual(left["version_vector"], right["version_vector"])

    def test_merge_idempotent(self):
        a = _state([1, 0, 0], {"u1": "milk"}, ["u1"])
        m = crdt.merge(a, a)
        self.assertEqual(m["items"], a["items"])
        self.assertEqual(sorted(m["tombstone"]), sorted(a["tombstone"]))
        self.assertEqual(m["version_vector"], a["version_vector"])

    def test_merge_union_tombstone(self):
        # 只并 items 不并 tombstone 会导致"删了的又冒回来"
        a = _state([1, 0, 0], {"u1": "milk"}, ["u1"])   # N1 删了 milk
        b = _state([1, 1, 0], {"u1": "milk", "u2": "bread"}, [])
        m = crdt.merge(a, b)
        self.assertIn("u1", m["tombstone"])
        self.assertEqual(crdt.visible_names(m), {"bread"})   # milk 保持删除

    def test_case7_observed_remove(self):
        # 跨分区并发删除：N1 删 apple（只删见过的 u1），N2 并发新加 apple（u2）
        # 合并后 apple 必须保留（u2 没被 N1 观察过，删不掉）
        n1 = _state([2, 0, 0], {"u1": "apple"}, ["u1"])
        n2 = _state([1, 1, 0], {"u1": "apple", "u2": "apple"}, [])
        m = crdt.merge(n1, n2)
        self.assertEqual(crdt.visible_names(m), {"apple"})  # apple 保留
        self.assertEqual(m["version_vector"], [2, 1, 0])

    def test_json_round_trip(self):
        st = _state([1, 2, 0], {"u1": "milk", "u2": "bread"}, ["u1"])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "node_test.json")
            storage.save(path, {"user1": st})
            back = storage.load(path)
        self.assertEqual(back["user1"]["items"], st["items"])
        self.assertEqual(back["user1"]["tombstone"], st["tombstone"])
        self.assertEqual(back["user1"]["version_vector"], st["version_vector"])

    def test_load_missing_returns_empty(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(storage.load(os.path.join(d, "nope.json")), {})


if __name__ == "__main__":
    unittest.main()
