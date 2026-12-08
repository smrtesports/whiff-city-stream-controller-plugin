import copy
import importlib
import sys
import threading
import types
import unittest

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

PACKAGE_NAME = "com_smrtesports_WhiffCity"

if PACKAGE_NAME not in sys.modules:
    package = types.ModuleType(
        PACKAGE_NAME
    )

    package.__path__ = [str(ROOT)]

    sys.modules[PACKAGE_NAME] = package


state_module = importlib.import_module(
    f"{PACKAGE_NAME}.state_manager"
)

api_module = importlib.import_module(
    f"{PACKAGE_NAME}.api_client"
)

StateManager = state_module.StateManager
APIError = api_module.APIError


def make_scoreboard(
    set_id="set-a",
    left_score=0,
    right_score=0,
    ready=True,
    status="playing",
    managed=True,
    pending=False,
):
    return {
        "status": "success",

        "scoreboard_id": "test-scoreboard",

        "tournament_url":
            "https://start.gg/tournament/test",

        "stream_name": "test-stream",

        "players": [
            {
                "id": 1,
                "playerName": "Player A",
                "score": left_score,
            },
            {
                "id": 2,
                "playerName": "Player B",
                "score": right_score,
            },
        ],

        "game": {
            "id": "sf6",
            "round": "Grand Finals",
            "round_abbreviation": "GF",
        },

        "match": {
            "managed": managed,
            "id": set_id,
            "ready": ready,
            "status": status,
        },

        "submission": {
            "pending": pending,
        },
    }


class FakeAPI:
    def __init__(self):
        self.state = make_scoreboard()

        self.calls = []

        self.fail_next = False

        self._lock = threading.Lock()

    def get_scoreboard(self):
        with self._lock:
            self.calls.append(
                ("get_scoreboard",)
            )

            return copy.deepcopy(
                self.state
            )

    def increment(self, side):
        with self._lock:
            self.calls.append(
                ("increment", side)
            )

            index = (
                0 if side == "p1"
                else 1
            )

            self.state["players"][index][
                "score"
            ] += 1

            if self.fail_next:
                self.fail_next = False

                raise APIError(
                    "Response lost after commit",
                    code="connection_failed",
                )

            return copy.deepcopy(
                self.state
            )

    def submit_score(self, set_id):
        with self._lock:
            self.calls.append(
                ("submit", set_id)
            )

            if set_id != self.state[
                "match"
            ]["id"]:
                raise APIError(
                    "Active match changed",
                    code="active_match_changed",
                )

            self.state = make_scoreboard(
                set_id="set-b"
            )

            return copy.deepcopy(
                self.state
            )

    def rotate_set(self):
        with self._lock:
            self.calls.append(
                ("rotate",)
            )

            self.state = make_scoreboard(
                set_id="set-b"
            )

            return copy.deepcopy(
                self.state
            )

    def change_twitch_category(
        self,
        game_name,
    ):
        with self._lock:
            self.calls.append(
                ("twitch", game_name)
            )


class StateManagerTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeAPI()

        self.manager = StateManager(
            self.api
        )

        self.errors = []

        self.refresh()

    def refresh(self):
        self.manager.refresh(
            force=True
        )

        self.wait()

    def wait(self):
        self.manager._operations.join()

    def scoreboard(self):
        return self.manager.snapshot()[
            "scoreboard"
        ]

    def test_initial_state(self):
        snapshot = self.manager.snapshot()

        self.assertTrue(
            snapshot["connected"]
        )

        self.assertEqual(
            "set-a",
            snapshot["scoreboard"][
                "match"
            ]["id"],
        )

    def test_ordered_score_increments(self):
        for _ in range(3):
            accepted = self.manager.execute(
                lambda: self.api.increment(
                    "p1"
                ),

                on_error=self.errors.append,
            )

            self.assertTrue(accepted)

        self.wait()

        self.assertEqual(
            3,
            self.scoreboard()[
                "players"
            ][0]["score"],
        )

        self.assertEqual(
            [],
            self.errors,
        )

    def test_submit_changes_active_match(self):
        self.manager.execute(
            lambda: self.api.submit_score(
                "set-a"
            ),

            require_managed=True,

            on_error=self.errors.append,
        )

        self.wait()

        self.assertEqual(
            "set-b",
            self.scoreboard()[
                "match"
            ]["id"],
        )

    def test_stale_operation_is_rejected(self):
        original_identity = (
            self.manager.current_identity()
        )

        self.manager.execute(
            self.api.rotate_set,

            require_ready=False,

            require_managed=True,
        )

        self.wait()

        accepted = self.manager.execute(
            lambda: self.api.increment(
                "p1"
            ),

            expected_identity=(
                original_identity
            ),

            on_error=self.errors.append,
        )

        self.assertFalse(accepted)

        self.assertEqual(
            "active_match_changed",
            self.errors[-1].code,
        )

        self.assertEqual(
            0,
            self.scoreboard()[
                "players"
            ][0]["score"],
        )

    def test_queued_operation_does_not_cross_matches(self):
        started = threading.Event()
        release = threading.Event()

        def delayed_submission():
            started.set()

            if not release.wait(timeout=2):
                raise RuntimeError(
                    "Test timed out"
                )

            return self.api.submit_score(
                "set-a"
            )

        self.manager.execute(
            delayed_submission,

            require_managed=True,
        )

        try:
            self.assertTrue(
                started.wait(timeout=2)
            )

            self.manager.execute(
                lambda: self.api.increment(
                    "p1"
                ),

                on_error=self.errors.append,
            )

        finally:
            release.set()

        self.wait()

        self.assertEqual(
            "set-b",
            self.scoreboard()[
                "match"
            ]["id"],
        )

        self.assertEqual(
            0,
            self.scoreboard()[
                "players"
            ][0]["score"],
        )

        self.assertEqual(
            "active_match_changed",
            self.errors[-1].code,
        )

    def test_scoring_blocked_when_waiting(self):
        self.api.state = make_scoreboard(
            set_id=None,

            ready=False,

            status="waiting_entrants",
        )

        self.refresh()

        accepted = self.manager.execute(
            lambda: self.api.increment(
                "p1"
            ),

            on_error=self.errors.append,
        )

        self.assertFalse(accepted)

        self.assertEqual(
            "no_active_match",
            self.errors[-1].code,
        )

    def test_rotation_allowed_when_waiting(self):
        self.api.state = make_scoreboard(
            set_id=None,

            ready=False,

            status="waiting_entrants",
        )

        self.refresh()

        accepted = self.manager.execute(
            self.api.rotate_set,

            require_ready=False,

            require_managed=True,

            on_error=self.errors.append,
        )

        self.assertTrue(accepted)

        self.wait()

        self.assertEqual(
            "set-b",
            self.scoreboard()[
                "match"
            ]["id"],
        )

    def test_pending_submission_blocks_controls(self):
        self.api.state = make_scoreboard(
            pending=True,

            ready=False,

            status="submitting",
        )

        self.refresh()

        accepted = self.manager.execute(
            self.api.rotate_set,

            require_ready=False,

            require_managed=True,

            on_error=self.errors.append,
        )

        self.assertFalse(accepted)

        self.assertEqual(
            "submission_pending",
            self.errors[-1].code,
        )

    def test_manual_mode_allows_scoring(self):
        self.api.state = make_scoreboard(
            set_id=None,

            managed=False,

            status="manual",
        )

        self.refresh()

        accepted = self.manager.execute(
            lambda: self.api.increment(
                "p1"
            ),
        )

        self.assertTrue(accepted)

        self.wait()

        self.assertEqual(
            1,
            self.scoreboard()[
                "players"
            ][0]["score"],
        )

    def test_manual_mode_rejects_submission(self):
        self.api.state = make_scoreboard(
            set_id=None,

            managed=False,

            status="manual",
        )

        self.refresh()

        accepted = self.manager.execute(
            lambda: self.api.submit_score(
                "set-a"
            ),

            require_managed=True,

            on_error=self.errors.append,
        )

        self.assertFalse(accepted)

        self.assertEqual(
            "queue_manager_unavailable",
            self.errors[-1].code,
        )

    def test_failed_mutation_is_not_retried(self):
        self.api.fail_next = True

        self.manager.execute(
            lambda: self.api.increment(
                "p1"
            ),

            on_error=self.errors.append,
        )

        self.wait()

        increments = [
            call
            for call in self.api.calls
            if call[0] == "increment"
        ]

        self.assertEqual(
            1,
            len(increments),
        )

        self.assertEqual(
            1,
            self.scoreboard()[
                "players"
            ][0]["score"],
        )

        self.assertTrue(
            self.manager.snapshot()[
                "connected"
            ]
        )

    def test_twitch_worker_is_independent(self):
        started = threading.Event()
        release = threading.Event()

        def delayed_increment():
            started.set()

            if not release.wait(timeout=2):
                raise RuntimeError(
                    "Test timed out"
                )

            return self.api.increment(
                "p1"
            )

        self.manager.execute(
            delayed_increment
        )

        try:
            self.assertTrue(
                started.wait(timeout=2)
            )

            self.manager.change_category(
                "Tekken 8"
            )

            self.manager._twitch_operations.join()

            self.assertIn(
                ("twitch", "Tekken 8"),
                self.api.calls,
            )

        finally:
            release.set()

        self.wait()


if __name__ == "__main__":
    unittest.main()