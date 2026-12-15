# Copyright 2024 GÉANT Vereniging.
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
import json
from pathlib import Path

import responses
from starlette import status

from lso.playbook import run_playbook

TEST_CALLBACK_URL = "http://localhost/callback"
TEST_PROGRESS_URL = "http://localhost/progress"


@responses.activate
def test_playbook_execution() -> None:
    callback = responses.post(TEST_CALLBACK_URL)
    run_playbook(
        playbook_path=Path(__file__).parent / "test-playbook.yaml",
        extra_vars={},
        inventory=[{"path": "hosts.yml", "content": "all:\n  hosts:\n    localhost:\n      ansible_connection: local\n"}],
        callback=TEST_CALLBACK_URL,
        progress=TEST_PROGRESS_URL,
        progress_is_incremental=True,
    )

    responses.assert_call_count(TEST_CALLBACK_URL, 1)
    assert callback.status == status.HTTP_200_OK


@responses.activate
def test_playbook_execution_with_check_and_diff() -> None:
    callback = responses.post(TEST_CALLBACK_URL)
    run_playbook(
        playbook_path=Path(__file__).parent / "test-playbook.yaml",
        extra_vars={},
        inventory=[{"path": "hosts.yml", "content": "all:\n  hosts:\n    localhost:\n      ansible_connection: local\n"}],
        callback=TEST_CALLBACK_URL,
        progress=TEST_PROGRESS_URL,
        progress_is_incremental=True,
        check=True,
        diff=True,
    )

    responses.assert_call_count(TEST_CALLBACK_URL, 1)
    assert callback.status == status.HTTP_200_OK


def _run_tagged_playbook(**kwargs: str) -> str:
    """Run the tagged test playbook and return the output the callback received."""
    callback = responses.post(TEST_CALLBACK_URL)
    run_playbook(
        playbook_path=Path(__file__).parent / "test-playbook-tags.yaml",
        extra_vars={},
        inventory=[
            {"path": "hosts.yml", "content": "all:\n  hosts:\n    localhost:\n      ansible_connection: local\n"},
        ],
        callback=TEST_CALLBACK_URL,
        progress=TEST_PROGRESS_URL,
        progress_is_incremental=True,
        **kwargs,
    )
    responses.assert_call_count(TEST_CALLBACK_URL, 1)
    return "\n".join(json.loads(callback.calls[0].request.body)["output"])


@responses.activate
def test_playbook_execution_with_tags_runs_only_tagged_tasks() -> None:
    output = _run_tagged_playbook(tags="alpha")

    assert "ran-alpha" in output
    assert "ran-beta" not in output


@responses.activate
def test_playbook_execution_with_skip_tags_skips_tagged_tasks() -> None:
    output = _run_tagged_playbook(skip_tags="alpha")

    assert "ran-alpha" not in output
    assert "ran-beta" in output
