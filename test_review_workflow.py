"""Exercise the persisted human-review contract through independent CLI processes."""

from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "examples/chanel-brief.json"


def review_dependencies_available():
    try:
        return find_spec("langgraph.graph") is not None and find_spec("langgraph.checkpoint.sqlite") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(review_dependencies_available(), "Install requirements-review.txt for LangGraph tests")
class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.command = [
            sys.executable, "-B", str(ROOT / "ad_pipeline.py"),
            "review", "--db", str(Path(workspace.name) / "review.sqlite3"), "--thread", "chanel",
        ]

    def call_cli(self, *args):
        return subprocess.run(
            [*self.command, *args], cwd=ROOT, capture_output=True,
            text=True, encoding="utf-8", timeout=30, check=False,
        )

    def run_review(self, *args):
        result = self.call_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def assert_blocked(self, message, *args):
        result = self.call_cli(*args)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_revision_reopens_review_and_exports_only_the_approved_plan(self):
        first = self.run_review("start", str(FIXTURE))
        self.assertEqual(first["status"], "awaiting_review")
        self.assertEqual(first["revision"], 1)
        self.assertEqual(first["qa"]["status"], "pass")
        self.assertEqual(first["decisions"], [])
        self.assertEqual(self.run_review("status"), first)
        self.assert_blocked("Export requires human approval", "export")

        replacement = "제품과 얼굴이 겹치지 않도록 손을 살짝 내리고 2초간 구도를 유지한다."
        note = "제품 가독성을 높인다."
        second = self.run_review(
            "decide", "revise", "--revision", "1", "--shot", "2",
            "--direction", replacement, "--note", note,
        )
        self.assertEqual(second["status"], "awaiting_review")
        self.assertEqual(second["revision"], 2)
        self.assertEqual(second["qa"]["status"], "pass")
        expected_shots = [dict(shot) for shot in first["treatment"]["shots"]]
        expected_shots[1]["direction"] = replacement
        self.assertEqual(second["treatment"]["shots"], expected_shots)
        self.assertEqual(second["reference_analysis"], first["reference_analysis"])
        self.assertEqual(second["decisions"], [{
            "action": "revise", "revision": 1, "note": note,
            "shot": 2, "direction": replacement,
        }])
        self.assert_blocked("Current revision is 2", "decide", "approve", "--revision", "1")
        self.assert_blocked("Export requires human approval", "export")
        self.assertEqual(self.run_review("status"), second)

        approved = self.run_review("decide", "approve", "--revision", "2")
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["decisions"], [
            *second["decisions"], {"action": "approve", "revision": 2},
        ])
        exported = self.run_review("export")
        self.assertEqual(exported["review"], approved)
        self.assertEqual(exported["treatment"], second["treatment"])
        self.assertEqual(exported["reference_analysis"], first["reference_analysis"])
        self.assertEqual(exported["qa"], second["qa"])

    def test_rejection_is_recorded_and_blocks_export(self):
        self.run_review("start", str(FIXTURE))
        self.assert_blocked("--note", "decide", "reject", "--revision", "1")
        rejected = self.run_review("decide", "reject", "--revision", "1", "--note", "제품이 가려진다.")
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["decisions"], [
            {"action": "reject", "revision": 1, "note": "제품이 가려진다."},
        ])
        self.assert_blocked("Export requires human approval", "export")
        self.assert_blocked("no pending human review", "decide", "approve", "--revision", "1")
        self.assertEqual(self.run_review("status"), rejected)

    def test_concurrent_approvals_only_record_one_decision(self):
        self.run_review("start", str(FIXTURE))
        with ThreadPoolExecutor(max_workers=2) as executor:
            attempts = [
                executor.submit(self.call_cli, "decide", "approve", "--revision", "1", "--note", note)
                for note in ("first reviewer", "second reviewer")
            ]
            results = [attempt.result() for attempt in attempts]
        self.assertEqual(sorted(result.returncode for result in results), [0, 1])
        accepted = next(result for result in results if result.returncode == 0)
        refused = next(result for result in results if result.returncode == 1)
        self.assertIn("no pending human review", refused.stderr)
        approval = json.loads(accepted.stdout)
        status = self.run_review("status")
        self.assertEqual(status, approval)
        self.assertEqual(status["status"], "approved")
        self.assertEqual(len(status["decisions"]), 1)
        self.assertEqual(self.run_review("export")["review"], status)


if __name__ == "__main__":
    unittest.main()
