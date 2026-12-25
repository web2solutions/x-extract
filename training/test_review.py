"""034/T-001: only catalog labels, with disjoint identities and no numeric food targets."""

import unittest

from review import examples


class ReviewTest(unittest.TestCase):
    def test_partition(self) -> None:
        rows = [{"name": f"Item {index}", "type": "compound"} for index in range(100)]
        sets = examples(rows)
        self.assertEqual(set(sets), {"train", "valid", "test"})
        names = [{item["name"] for item in group} for group in sets.values()]
        self.assertEqual(sum(map(len, names)), len(set.union(*names)))
        self.assertTrue(all(names))
        self.assertEqual(examples(rows), examples(list(reversed(rows))))

    def test_near_matches(self):
        groups = examples([{"name": f"Item {i}"} for i in range(80)])
        for group in groups.values():
            self.assertTrue(any(" XR" in item["messages"][1]["content"] for item in group))
