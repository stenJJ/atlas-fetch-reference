"""A durable local download-queue state machine.

NEW reference implementation written for this portfolio. It is not extracted from
any private project; it demonstrates, with synthetic data, the kind of queue design
used in a private video-download-manager project (see the architecture note in
docs/ARCHITECTURE.md), generalized to any downloadable media file.

Design goals demonstrated here:
- Durable state: the queue survives a process restart by persisting to a JSON file
  after every state change, using atomic replace (write-then-rename) so a crash
  mid-write never corrupts the file.
- A small, explicit state machine: queued -> downloading -> {complete, failed,
  skipped, review}. Only forward transitions that make sense are allowed; invalid
  transitions raise rather than silently succeeding.
- Pause/resume: a paused job remembers its progress (bytes transferred) so resuming
  does not restart from zero.
- Retry with a bounded attempt count, to avoid retrying a permanently-broken source
  forever.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

STATES = {"queued", "downloading", "paused", "complete", "failed", "skipped", "review"}

# Explicit allowed transitions. Anything not listed here is rejected.
TRANSITIONS = {
    "queued": {"downloading", "skipped"},
    "downloading": {"paused", "complete", "failed", "review"},
    "paused": {"downloading", "skipped"},
    "failed": {"queued"},  # explicit retry only
    "review": {"queued", "skipped"},  # a human/automatic reviewer decided
    "complete": set(),  # terminal
    "skipped": set(),  # terminal
}

MAX_ATTEMPTS = 5


class InvalidTransition(ValueError):
    pass


@dataclass
class Job:
    id: str
    url: str
    title: str
    state: str = "queued"
    bytes_done: int = 0
    bytes_total: int = 0
    attempts: int = 0
    sha256: Optional[str] = None
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Job":
        return cls(**data)


class Queue:
    """A JSON-file-backed job queue. One process should own a given path at a time."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._jobs: dict[str, Job] = {}
        if self.path.is_file():
            self._load()

    def _load(self) -> None:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self._jobs = {j["id"]: Job.from_dict(j) for j in raw.get("jobs", [])}

    def _save(self) -> None:
        data = {"jobs": [j.to_dict() for j in self._jobs.values()]}
        staging = self.path.with_suffix(self.path.suffix + ".new")
        staging.write_text(json.dumps(data, indent=2), encoding="utf-8")
        staging.replace(self.path)  # atomic on POSIX and Windows

    def add(self, url: str, title: str, bytes_total: int = 0) -> Job:
        job = Job(id=uuid.uuid4().hex, url=url, title=title, bytes_total=bytes_total)
        self._jobs[job.id] = job
        self._save()
        return job

    def get(self, job_id: str) -> Job:
        return self._jobs[job_id]

    def all(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created)

    def transition(self, job_id: str, new_state: str, **updates) -> Job:
        job = self._jobs[job_id]
        if new_state not in STATES:
            raise ValueError(f"Unknown state: {new_state}")
        if new_state not in TRANSITIONS[job.state]:
            raise InvalidTransition(f"Cannot go from {job.state!r} to {new_state!r}")
        if new_state == "queued" and job.state == "failed":
            if job.attempts >= MAX_ATTEMPTS:
                raise InvalidTransition(f"Job {job_id} has exhausted {MAX_ATTEMPTS} attempts")
            job.attempts += 1
        job.state = new_state
        job.updated = time.time()
        for key, value in updates.items():
            setattr(job, key, value)
        self._save()
        return job

    def progress(self, job_id: str, bytes_done: int) -> Job:
        """Update progress on a downloading job without changing its state."""
        job = self._jobs[job_id]
        if job.state != "downloading":
            raise InvalidTransition(f"Cannot report progress on a job in state {job.state!r}")
        job.bytes_done = bytes_done
        job.updated = time.time()
        self._save()
        return job

    def pending(self) -> list[Job]:
        return [j for j in self.all() if j.state in ("queued", "paused")]
