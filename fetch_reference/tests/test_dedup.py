import tempfile
import unittest
from pathlib import Path

from fetch_reference.dedup import MediaRecord, exact_duplicates, review_candidates, sha256_of


def _write(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path


class Sha256Tests(unittest.TestCase):
    def test_identical_content_has_identical_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _write(Path(tmp) / "a.bin", b"synthetic test payload " * 1000)
            b = _write(Path(tmp) / "b.bin", b"synthetic test payload " * 1000)
            self.assertEqual(sha256_of(a), sha256_of(b))

    def test_different_content_has_different_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _write(Path(tmp) / "a.bin", b"synthetic payload one")
            b = _write(Path(tmp) / "b.bin", b"synthetic payload two, longer")
            self.assertNotEqual(sha256_of(a), sha256_of(b))

    def test_hash_is_stable_across_chunk_boundary(self):
        # Content deliberately larger than CHUNK_SIZE to exercise multi-chunk reads.
        with tempfile.TemporaryDirectory() as tmp:
            payload = b"x" * (1024 * 1024 + 123)
            a = _write(Path(tmp) / "a.bin", payload)
            b = _write(Path(tmp) / "b.bin", payload)
            self.assertEqual(sha256_of(a), sha256_of(b))


class ExactDuplicatesTests(unittest.TestCase):
    def test_groups_only_matching_hashes(self):
        records = [
            MediaRecord(Path("a.mp4"), "hash1", 120.0, 1000),
            MediaRecord(Path("b.mp4"), "hash1", 120.0, 1000),
            MediaRecord(Path("c.mp4"), "hash2", 60.0, 500),
        ]
        groups = exact_duplicates(records)
        self.assertEqual(groups, {"hash1": [Path("a.mp4"), Path("b.mp4")]})

    def test_no_duplicates_returns_empty(self):
        records = [
            MediaRecord(Path("a.mp4"), "hash1", 120.0, 1000),
            MediaRecord(Path("b.mp4"), "hash2", 60.0, 500),
        ]
        self.assertEqual(exact_duplicates(records), {})


class ReviewCandidatesTests(unittest.TestCase):
    def test_similar_duration_and_size_is_flagged_for_review(self):
        records = [
            MediaRecord(Path("a.mp4"), "hashA", 120.0, 100_000),
            MediaRecord(Path("b.mp4"), "hashB", 120.4, 102_000),  # within tolerance
        ]
        pairs = review_candidates(records)
        self.assertEqual(pairs, [(Path("a.mp4"), Path("b.mp4"))])

    def test_different_duration_is_not_flagged(self):
        records = [
            MediaRecord(Path("a.mp4"), "hashA", 120.0, 100_000),
            MediaRecord(Path("b.mp4"), "hashB", 300.0, 100_000),
        ]
        self.assertEqual(review_candidates(records), [])

    def test_exact_duplicates_are_excluded_from_review_candidates(self):
        records = [
            MediaRecord(Path("a.mp4"), "same_hash", 120.0, 100_000),
            MediaRecord(Path("b.mp4"), "same_hash", 120.0, 100_000),
        ]
        # These are exact duplicates, not merely "review" candidates.
        self.assertEqual(review_candidates(records), [])

    def test_never_claims_duplicates_only_flags_for_review(self):
        # Even a very close match is returned as a pair to review, not auto-merged
        # or deleted -- the function has no deletion/merge side effect at all.
        records = [
            MediaRecord(Path("a.mp4"), "hashA", 60.0, 50_000),
            MediaRecord(Path("b.mp4"), "hashB", 60.01, 50_001),
        ]
        pairs = review_candidates(records)
        self.assertEqual(len(pairs), 1)
        self.assertIsInstance(pairs[0], tuple)


if __name__ == "__main__":
    unittest.main()
