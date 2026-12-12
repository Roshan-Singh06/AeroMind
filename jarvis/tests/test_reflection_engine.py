import os
import tempfile
import unittest

from core import engineering, learning, reflection


class JarvisReflectionTests(unittest.TestCase):
    def setUp(self):
        handle, path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)
        self.path = path
        learning.DB_PATH = path
        reflection.DB_PATH = path
        learning._db().close()

    def tearDown(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def test_safe_arithmetic_and_decimal_cross_check(self):
        result = engineering.calculate("(100000 / 17) * 1.5")
        self.assertTrue(result["cross_check"]["matches"])
        self.assertAlmostEqual(result["result"], 8823.529411764706)

    def test_rejects_arbitrary_code(self):
        with self.assertRaises(ValueError):
            engineering.calculate("__import__('os').system('echo unsafe')")

    def test_project_scoped_verified_retrieval(self):
        item_id = learning.add_evidence(
            "Hydraulic press sizing", "Pressure equals force divided by piston area.",
            ["test://engineering"], source_type="test", project="hydraulic press"
        )
        learning.review_evidence(item_id, True, "Test reviewer")
        self.assertEqual(len(learning.search_verified("pressure piston area", project="hydraulic press")), 1)
        self.assertEqual(len(learning.search_verified("pressure piston area", project="airfoil research")), 0)

    def test_feedback_links_to_memory_and_reflection_counts_it(self):
        memory_id = learning.add_candidate_memory("project", "User prefers calculations with explicit units.")
        learning.review_memory(memory_id, True)
        retrieved = learning.search_memories("calculations explicit units")
        feedback_id = learning.record_feedback(
            "Show a calculation", "Here is the calculation.", "positive",
            retrieved_items=[{"entity_type": "memory", "id": memory_id}]
        )
        self.assertGreater(feedback_id, 0)
        report = reflection.run_reflection()
        row = next(x for x in report["memory_usage"] if x["id"] == memory_id)
        self.assertEqual(row["positive_feedback"], 1)
        self.assertGreaterEqual(row["retrievals"], 1)


if __name__ == "__main__":
    unittest.main()
