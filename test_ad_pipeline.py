import copy
import json
from pathlib import Path
import unittest

from ad_pipeline import clean_reference_url, supervise


FIXTURE = json.loads((Path(__file__).parent / "examples/chanel-brief.json").read_text(encoding="utf-8"))


class PipelineTests(unittest.TestCase):
    def test_observed_timestamp_flows_through_all_workers(self):
        result = supervise(FIXTURE)
        reference = result["reference_analysis"]
        treatment = result["treatment"]
        self.assertEqual(result["execution"]["completed_roles"], ["reference", "treatment", "qa"])
        self.assertEqual(reference["time_s"], 10)
        self.assertTrue(reference["anchor_url"].endswith("&t=10s"))
        self.assertEqual(treatment["reference_anchor"], reference["anchor_url"])
        self.assertEqual(treatment["shots"][0]["start_s"], 0)
        self.assertEqual(treatment["shots"][-1]["end_s"], 30)
        self.assertEqual(result["qa"]["status"], "pass")
        self.assertEqual(result["qa"]["checks"], {key: True for key in result["qa"]["checks"]})

    def test_unverified_timecode_becomes_visual_locator(self):
        sample = copy.deepcopy(FIXTURE)
        sample["reference"]["evidence"]["timecode_status"] = "unverified"
        result = supervise(sample)
        reference = result["reference_analysis"]
        self.assertIsNone(reference["time_s"])
        self.assertNotIn("&t=", reference["anchor_url"])
        self.assertIn("시간은 미확인", reference["review_note"])
        self.assertTrue(reference["observed_shot"])
        self.assertTrue(result["qa"]["checks"]["timecode_handled"])

    def test_timestamp_outside_the_reference_is_rejected(self):
        sample = copy.deepcopy(FIXTURE)
        sample["reference"]["evidence"]["time_s"] = 40
        with self.assertRaisesRegex(ValueError, "must fall inside the clip"):
            supervise(sample)

    def test_reference_link_is_anchored_to_expected_origin(self):
        self.assertEqual(
            clean_reference_url("https://youtu.be/AIyVIdqaLKc?t=5"),
            "https://www.youtube.com/watch?v=AIyVIdqaLKc",
        )
        with self.assertRaises(ValueError):
            clean_reference_url("https://youtube.com@unrelated.example/watch?v=AIyVIdqaLKc")


if __name__ == "__main__":
    unittest.main()
