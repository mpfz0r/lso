# Copyright 2023-2025 GÉANT Vereniging.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Module that gathers common API responses and data models."""

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from pydantic import HttpUrl

from lso.config import ExecutorType, settings
from lso.schema import InventoryFile
from lso.tasks import register_queued_job, run_playbook_proc_task
from lso.utils import get_thread_pool


def get_playbook_path(playbook_name: Path) -> Path:
    """Get the path of a playbook on the local filesystem."""
    return Path(settings.ANSIBLE_PLAYBOOKS_ROOT_DIR) / playbook_name


def run_playbook(
    playbook_path: Path,
    extra_vars: dict[str, Any],
    inventory: list[InventoryFile],
    callback: HttpUrl | None,
    progress: HttpUrl | None,
    *,
    progress_is_incremental: bool,
    check: bool = False,
    diff: bool = False,
    verbosity: int = 0,
    limit: str | None = None,
    tags: str | None = None,
    skip_tags: str | None = None,
    assets: list[InventoryFile] | None = None,
) -> UUID:
    """Run an Ansible playbook against a specified inventory.

    :param Path playbook_path: Playbook to be executed.
    :param dict[str, Any] extra_vars: Any extra vars needed for the playbook to run.
    :param list[InventoryFile] inventory: List of inventory file entries written into the ansible-runner
                                          ``private_data_dir/inventory/`` directory.
    :param HttpUrl callback: Callback URL where the playbook should send a status update when execution is completed.
                             This is used for workflow-orchestrator to continue with the next step in a workflow.
    :param HttpUrl progress: URL where LSO sends progress updates as the playbook executes.
    :param bool progress_is_incremental: Whether progress updates are sent incrementally or contain the whole history.
    :param bool check: Run Ansible in check mode (``--check``), simulating changes without applying them.
    :param bool diff: Show file diffs (``--diff``) for any template or file changes.
    :param int verbosity: Ansible verbosity level (0–4), maps to ``-v`` through ``-vvvv``.
    :param str | None limit: Limit execution to a subset of hosts (``--limit``).
    :param str | None tags: Only run tasks carrying one of these comma-separated tags (``--tags``).
    :param str | None skip_tags: Skip tasks carrying one of these comma-separated tags (``--skip-tags``).
    :param list[InventoryFile] | None assets: Optional non-inventory files written to ``private_data_dir/assets/``.
    :return UUID: Job ID of the launched playbook.
    """
    job_id = uuid4()
    callback_str = None
    progress_str = None
    if callback:
        callback_str = str(callback)
    if progress:
        progress_str = str(progress)

    if settings.EXECUTOR == ExecutorType.THREADPOOL:
        # Known from now on: a job waiting for a free thread answers pending, not 404, so a caller
        # polling it does not take it for gone while it waits.
        register_queued_job(str(job_id))
        executor = get_thread_pool()
        executor_handle = executor.submit(
            run_playbook_proc_task,
            str(job_id),
            str(playbook_path),
            extra_vars,
            inventory,
            callback_str,
            progress_str,
            progress_is_incremental=progress_is_incremental,
            check=check,
            diff=diff,
            verbosity=verbosity,
            limit=limit,
            tags=tags,
            skip_tags=skip_tags,
            assets=assets,
        )
        if settings.TESTING:
            executor_handle.result()

    return job_id
