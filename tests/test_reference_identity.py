"""Offline identity/readiness/retry regressions; no Muse account or browser."""
import base64
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import MuseEngine, MuseGenerationError


def card(ref, busy=False, failed=False, conflict=False):
    return dict(ref=ref, busy=busy, failed=failed, conflict=conflict)


class ReferenceIdentityTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.clock = 100.0
        self.sent = []
        self.engine = MuseEngine(SimpleNamespace(profile_dir=self.home.name))
        self.engine._clear_attachments = lambda: None
        self.engine._set_input_files = self.set_files
        self.scenario = lambda: [card(n) for n in sorted({n for n, _ in self.sent})]
        self.initial = {"cards": [], "failed": False}
        self.engine.page = SimpleNamespace(js=self.state)

    def set_files(self, paths):
        self.assertEqual(len(paths), 1)
        self.assertTrue(Path(paths[0]).is_file())
        ref = int(Path(paths[0]).stem.split("_")[-1])
        self.sent.append((ref, self.clock))

    def state(self, script):
        # A count-only selector must never control this flow.
        self.assertEqual(script, self.engine._REFERENCE_STATE_JS)
        if not self.sent:
            return self.initial
        return {"cards": self.scenario(), "failed": False}

    def sleep(self, seconds):
        self.clock += seconds

    def upload(self, n=2, deadline=None):
        refs = ["data:image/png;base64," + base64.b64encode(str(i).encode()).decode()
                for i in range(n)]
        with patch("engine.time.monotonic", lambda: self.clock), patch("engine.time.sleep", self.sleep):
            return self.engine._attach_images(refs, deadline=deadline)

    def assert_clean(self):
        self.assertEqual(list(Path(self.home.name).iterdir()), [])

    def test_order_and_processing_stability_before_next_upload(self):
        def scenario():
            return [card(n, busy=self.clock - t < 1.2) for n, t in self.sent]
        self.scenario = scenario
        upload = self.upload()
        self.assertEqual([n for n, _ in self.sent], [1, 2])
        self.assertGreaterEqual(self.sent[1][1] - self.sent[0][1], 1.8)
        self.assertEqual(len(upload["hashes"]), 2)
        self.assertEqual(Path(upload["dir"]).parent, Path(self.home.name))

    def test_missing_card_retried_once_after_eight_seconds(self):
        self.scenario = lambda: [card(1)] + ([card(2)] if sum(n == 2 for n, _ in self.sent) == 2 else [])
        self.upload()
        self.assertEqual([n for n, _ in self.sent], [1, 2, 2])
        self.assertGreaterEqual(self.sent[2][1] - self.sent[1][1], 8.0)

    def test_never_arriving_card_fails_and_cleans(self):
        self.scenario = lambda: []
        with self.assertRaisesRegex(MuseGenerationError, "第 1.*超时"):
            self.upload(n=1)
        self.assertEqual(len(self.sent), 2)
        self.assertLessEqual(self.clock, 130.0001)
        self.assert_clean()

    def test_processing_card_is_not_retried(self):
        self.scenario = lambda: [card(1, busy=self.clock - self.sent[0][1] < 12)]
        self.upload(n=1)
        self.assertEqual(len(self.sent), 1)

    def test_unnamed_arrival_is_not_retried(self):
        self.scenario = lambda: [card(None, busy=True)] if self.clock - self.sent[0][1] < 12 else [card(1)]
        self.upload(n=1)
        self.assertEqual(len(self.sent), 1)

    def test_previous_identity_must_remain_present(self):
        self.scenario = lambda: [card(1)] if len(self.sent) == 1 else [card(2)]
        with self.assertRaisesRegex(MuseGenerationError, "1.*丢失"):
            self.upload()
        self.assert_clean()

    def test_rejects_duplicate_identity(self):
        self.scenario = lambda: [card(1), card(1)]
        with self.assertRaisesRegex(MuseGenerationError, "身份重复"):
            self.upload()
        self.assertEqual(len(self.sent), 1)
        self.assert_clean()

    def test_rejects_unexpected_identity(self):
        self.scenario = lambda: [card(3)]
        with self.assertRaisesRegex(MuseGenerationError, "不匹配"):
            self.upload()
        self.assert_clean()

    def test_rejects_failure_and_identity_conflict(self):
        for flag in ("failed", "conflict"):
            self.sent.clear()
            self.scenario = lambda flag=flag: [card(1, **{flag: True})]
            with self.assertRaisesRegex(MuseGenerationError, "被拒绝或身份冲突"):
                self.upload()
            self.assertEqual(len(self.sent), 1)
            self.assert_clean()

    def test_rejects_malformed_boolean(self):
        self.scenario = lambda: [card(1, busy=0)]
        with self.assertRaisesRegex(MuseGenerationError, "状态无法读取"):
            self.upload()
        self.assert_clean()

    def test_requires_initial_empty_composer(self):
        self.initial = {"cards": [card(1)], "failed": False}
        with self.assertRaisesRegex(MuseGenerationError, "清理未确认"):
            self.upload()
        self.assertEqual(self.sent, [])
        self.assert_clean()

    def test_generation_deadline_prevents_retry_and_extending_budget(self):
        self.scenario = lambda: []
        with self.assertRaisesRegex(MuseGenerationError, "超时"):
            self.upload(deadline=107.0)
        self.assertEqual(len(self.sent), 1)
        self.assertLessEqual(self.clock, 107.0001)
        self.assert_clean()

    def test_expired_deadline_never_submits_file(self):
        with self.assertRaisesRegex(MuseGenerationError, "准备超时"):
            self.upload(deadline=99.0)
        self.assertEqual(self.sent, [])
        self.assert_clean()

    def test_ready_observation_crossing_deadline_cannot_succeed(self):
        def state(script):
            if not self.sent:
                return self.initial
            if self.clock >= 100.6:
                self.clock = 101.0
            return {"cards": [card(1)], "failed": False}
        self.engine.page.js = state
        with self.assertRaisesRegex(MuseGenerationError, "超时"):
            self.upload(n=1, deadline=100.7)
        self.assertEqual(len(self.sent), 1)
        self.assert_clean()

    def test_late_empty_observation_cannot_trigger_retry(self):
        retries = []
        def state(script):
            self.clock = 109.0
            return {"cards": [], "failed": False}
        self.engine.page.js = state
        self.engine._set_input_files = lambda paths: retries.append((self.clock, paths))
        with patch("engine.time.monotonic", lambda: self.clock), patch("engine.time.sleep", self.sleep):
            with self.assertRaisesRegex(MuseGenerationError, "超时"):
                self.engine._wait_reference_uploads([1], 107.0, [], retry_path="reference_1.png")
        self.assertEqual(retries, [])

    def test_cdp_exception_fails_closed_and_cleans(self):
        self.engine._set_input_files = lambda _: (_ for _ in ()).throw(RuntimeError("CDP disconnected"))
        with self.assertRaises(MuseGenerationError) as caught:
            self.upload()
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)
        self.assert_clean()

    def test_global_upload_failure_is_not_retried(self):
        self.engine.page.js = lambda _: self.initial if not self.sent else {"cards": [], "failed": True}
        with self.assertRaisesRegex(MuseGenerationError, "被拒绝"):
            self.upload()
        self.assertEqual(len(self.sent), 1)
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
