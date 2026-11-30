"""Finished jobs leave the in-memory job store once JOB_RESULT_TTL_SEC has passed.

Without eviction every playbook run stays in memory for the life of the process,
so a periodic job grows the process until the host runs out of memory.
"""

from collections.abc import Callable
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from lso.config import settings
from lso.tasks import _register_running_job

PARAMS = {
    "playbook_name": "placeholder.yaml",
    "inventory": [{"path": "hosts.yml", "content": "all:\n  hosts:\n    host1.local: {}\n"}],
}


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    fake = FakeClock()
    with patch("lso.tasks.monotonic", new=fake):
        yield fake


def _run_job(client: TestClient) -> str:
    """Run a playbook to completion (TESTING runs it synchronously) and return its job id."""
    rv = client.post("/api/playbook/", json=PARAMS)
    assert rv.status_code == status.HTTP_201_CREATED, rv.text
    return rv.json()["job_id"]


def _status_code(client: TestClient, job_id: str) -> int:
    return client.get(f"/api/playbook/{job_id}").status_code


def test_finished_job_is_kept_within_ttl_and_evicted_after(
    client: TestClient, mocked_ansible_runner_run: Callable, clock: FakeClock
) -> None:
    with patch("lso.tasks.run", new=mocked_ansible_runner_run):
        old = _run_job(client)
        assert _status_code(client, old) == status.HTTP_200_OK

        clock.now += settings.JOB_RESULT_TTL_SEC - 1
        _run_job(client)
        assert _status_code(client, old) == status.HTTP_200_OK

        clock.now += 2
        new = _run_job(client)
        assert _status_code(client, old) == status.HTTP_404_NOT_FOUND
        assert _status_code(client, new) == status.HTTP_200_OK


def test_running_job_is_never_evicted(
    client: TestClient, mocked_ansible_runner_run: Callable, clock: FakeClock
) -> None:
    running = str(uuid4())
    _register_running_job(running)

    clock.now += settings.JOB_RESULT_TTL_SEC * 10
    with patch("lso.tasks.run", new=mocked_ansible_runner_run):
        _run_job(client)

    rv = client.get(f"/api/playbook/{running}")
    assert rv.status_code == status.HTTP_200_OK
    assert rv.json()["status"] == "running"


def test_finished_jobs_do_not_accumulate(
    client: TestClient, mocked_ansible_runner_run: Callable, clock: FakeClock
) -> None:
    """A periodic job keeps the store bounded: only jobs inside the TTL window remain."""
    interval = 300
    with patch("lso.tasks.run", new=mocked_ansible_runner_run):
        job_ids = []
        for _ in range(100):
            job_ids.append(_run_job(client))
            clock.now += interval

    kept = [job_id for job_id in job_ids if _status_code(client, job_id) == status.HTTP_200_OK]
    assert len(kept) <= settings.JOB_RESULT_TTL_SEC // interval + 1
    assert kept == job_ids[-len(kept) :]
