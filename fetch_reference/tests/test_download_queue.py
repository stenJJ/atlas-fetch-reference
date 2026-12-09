import tempfile
import unittest
from pathlib import Path

from fetch_reference.download_queue import InvalidTransition, Queue


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "queue.json"
        self.queue = Queue(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_job_is_queued_and_persists_across_reload(self):
        job = self.queue.add("https://example.test/video/1", "Sample clip one")
        self.assertEqual(job.state, "queued")
        reloaded = Queue(self.path)
        self.assertEqual(reloaded.get(job.id).title, "Sample clip one")

    def test_valid_lifecycle_queued_to_downloading_to_complete(self):
        job = self.queue.add("https://example.test/video/2", "Sample clip two")
        self.queue.transition(job.id, "downloading")
        self.queue.progress(job.id, 500)
        updated = self.queue.transition(job.id, "complete", sha256="abc123")
        self.assertEqual(updated.state, "complete")
        self.assertEqual(updated.bytes_done, 500)
        self.assertEqual(updated.sha256, "abc123")

    def test_invalid_transition_is_rejected(self):
        job = self.queue.add("https://example.test/video/3", "Sample clip three")
        with self.assertRaises(InvalidTransition):
            self.queue.transition(job.id, "complete")  # cannot skip downloading

    def test_terminal_states_accept_no_further_transitions(self):
        job = self.queue.add("https://example.test/video/4", "Sample clip four")
        self.queue.transition(job.id, "downloading")
        self.queue.transition(job.id, "complete")
        with self.assertRaises(InvalidTransition):
            self.queue.transition(job.id, "queued")

    def test_pause_then_resume_keeps_progress(self):
        job = self.queue.add("https://example.test/video/5", "Sample clip five")
        self.queue.transition(job.id, "downloading")
        self.queue.progress(job.id, 1234)
        self.queue.transition(job.id, "paused")
        resumed = self.queue.transition(job.id, "downloading")
        self.assertEqual(resumed.bytes_done, 1234)

    def test_retry_after_failure_is_bounded(self):
        job = self.queue.add("https://example.test/video/6", "Sample clip six")
        for _ in range(5):
            self.queue.transition(job.id, "downloading")
            self.queue.transition(job.id, "failed")
            self.queue.transition(job.id, "queued")  # retries 1..5 consumed here
        self.queue.transition(job.id, "downloading")
        self.queue.transition(job.id, "failed")
        with self.assertRaises(InvalidTransition):
            self.queue.transition(job.id, "queued")  # 6th retry: exhausted

    def test_progress_rejected_outside_downloading_state(self):
        job = self.queue.add("https://example.test/video/7", "Sample clip seven")
        with self.assertRaises(InvalidTransition):
            self.queue.progress(job.id, 10)

    def test_pending_lists_only_queued_and_paused(self):
        a = self.queue.add("https://example.test/video/8", "Clip A")
        b = self.queue.add("https://example.test/video/9", "Clip B")
        self.queue.transition(b.id, "downloading")
        self.queue.transition(b.id, "paused")
        c = self.queue.add("https://example.test/video/10", "Clip C")
        self.queue.transition(c.id, "downloading")
        self.queue.transition(c.id, "complete")
        pending_ids = {j.id for j in self.queue.pending()}
        self.assertEqual(pending_ids, {a.id, b.id})


if __name__ == "__main__":
    unittest.main()
