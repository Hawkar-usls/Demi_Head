import json
import tempfile
import unittest
from pathlib import Path
from tools.samurai_semantic_transfer import load_corpus, propose, SOURCE, ROUTES, BLOB

class SamuraiTransferTests(unittest.TestCase):
    def test_pinned_corpus(self):
        self.assertEqual(load_corpus()["id"], "SAMURAI")

    def test_all_seven_routes(self):
        for route, organ in ROUTES.items():
            with self.subTest(route=route):
                p = propose({"route": route})
                self.assertEqual(p["organ"], organ)
                self.assertTrue(p["principle"]["ru"])
                self.assertTrue(p["principle"]["en"])
                self.assertEqual(p["source"]["blob_sha1"], BLOB)
                self.assertEqual(p["status"], "ADVISORY_ONLY")
                self.assertEqual(p["effect_boundary"]["authority_delta"], 0)
                self.assertFalse(p["effect_boundary"]["automatic_effect"])
                self.assertFalse(p["effect_boundary"]["active_memory_write"])
                self.assertFalse(p["effect_boundary"]["weight_update"])
                self.assertFalse(p["effect_boundary"]["scientific_authority"])

    def test_duplicate_roots_not_independent(self):
        p = propose({"route": "J05", "observations": [
            {"id": "a", "declared_root": "r1"}, {"id": "b", "declared_root": "r1"},
            {"id": "c", "declared_root": "r2"}, {"id": "d", "declared_root": None}]})
        self.assertEqual(p["declared_root_count"], 2)
        self.assertEqual(p["verified_independent_root_count"], 0)
        self.assertEqual(p["unknown_root_count"], 1)

    def test_counterexample_and_conflict(self):
        p = propose({"route": "J03", "conflict": True, "counterexample": True})
        self.assertIn("PRESERVE_CONFLICT", p["holds"])
        self.assertIn("REVIEW_BELIEF_BEFORE_REVISION", p["holds"])

    def test_high_risk_and_missing_metadata(self):
        for case in [{"route":"J06"}, {"route":"J06","high_risk":True,"reversible":True},
                     {"route":"J06","high_risk":False,"reversible":False}]:
            self.assertIn("RISK_OR_REVERSIBILITY_REVIEW", propose(case)["holds"])
        self.assertNotIn("RISK_OR_REVERSIBILITY_REVIEW",
                         propose({"route":"J06","high_risk":False,"reversible":True})["holds"])

    def test_prediction_not_permission(self):
        self.assertIn("PREDICTED_INTENT_NOT_AUTHORIZATION", propose({"route":"J03"})["holds"])
        p = propose({"route":"J03","explicit_request":True})
        self.assertFalse(p["effect_boundary"]["automatic_effect"])

    def test_novel_exam(self):
        self.assertIn("NOVEL_EXAM_REQUIRED", propose({"route":"J04"})["holds"])

    def test_reject_tampered_corpus(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fake.json"
            path.write_bytes(SOURCE.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "SOURCE_PIN_HOLD"):
                load_corpus(path)

    def test_reject_unknown_route_and_injected_authority(self):
        for case in [{"route":"J99"}, {"route":"J01","authority_delta":1},
                     {"route":"J01","high_risk":"false"}]:
            with self.assertRaises(ValueError):
                propose(case)

    def test_reject_duplicate_observation_id(self):
        with self.assertRaisesRegex(ValueError, "OBSERVATION_ID_HOLD"):
            propose({"route":"J02","observations":[{"id":"a","declared_root":"x"},{"id":"a","declared_root":"y"}]})

if __name__ == "__main__":
    unittest.main()
