import copy
import importlib
import sys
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


api_module = importlib.import_module(
    f"{PACKAGE_NAME}.api_client"
)

state_module = importlib.import_module(
    f"{PACKAGE_NAME}.state_manager"
)

APIClient = api_module.APIClient
APIError = api_module.APIError
match_context = api_module.match_context
StateManager = state_module.StateManager


TOKEN_A = "a" * 64
TOKEN_B = "b" * 64


class RecordingAPIClient(APIClient):
    def __init__(self):
        super().__init__()

        self.requests = []

        self.scoreboard = {
            "status": "success",
            "scoreboard_id": "test",

            "tournament_url":
                "https://start.gg/tournament/test",

            "stream_name": "test-stream",

            "players": [
                {
                    "id": 1,
                    "score": 0,
                },
                {
                    "id": 2,
                    "score": 0,
                },
            ],

            "match": {
                "id": "set-a",
                "managed": True,
                "ready": True,
                "status": "playing",
                "context_token": TOKEN_A,
            },

            "submission": {
                "pending": False,
            },
        }

    def request(
        self,
        method,
        path,
        payload=None,
    ):
        self.requests.append(
            (
                method,
                path,
                copy.deepcopy(payload),
            )
        )

        if method == "GET":
            return copy.deepcopy(
                self.scoreboard
            )

        if path == "/scoreboard/p1/increment":
            expected = self.scoreboard[
                "match"
            ]["context_token"]

            if payload.get("context_token") != expected:
                raise APIError(
                    "The active match has changed",
                    status=409,
                    code="active_match_changed",
                )

            self.scoreboard[
                "players"
            ][0]["score"] += 1

        return copy.deepcopy(
            self.scoreboard
        )


class APIClientTest(unittest.TestCase):
    def setUp(self):
        self.api = RecordingAPIClient()

    def test_increment_includes_context
        :
        pass

    def test_increment_includes_context(self):
        with match_context(TOKEN_A):
            self.api.increment("p1")

        self.assertEqual(
            (
                "POST",
                "/scoreboard/p1/increment",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_decrement_includes_context(self):
        with match_context(TOKEN_A):
            self.api.decrement("p2")

        self.assertEqual(
            (
                "POST",
                "/scoreboard/p2/decrement",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_clear_includes_context(self):
        with match_context(TOKEN_A):
            self.api.clear_scores()

        self.assertEqual(
            (
                "POST",
                "/scoreboard/clear",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_swap_includes_context(self):
        with match_context(TOKEN_A):
            self.api.swap_sides()

        self.assertEqual(
            (
                "POST",
                "/scoreboard/swap",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_losers_toggle_includes_context(self):
        with match_context(TOKEN_A):
            self.api.toggle_losers("p1")

        self.assertEqual(
            (
                "POST",
                "/scoreboard/p1/losers/toggle",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_submit_includes_set_id_and_context(self):
        with match_context(TOKEN_A):
            self.api.submit_score("set-a")

        self.assertEqual(
            (
                "POST",
                "/queue/submit",
                {
                    "set_id": "set-a",
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_rotate_includes_context(self):
        with match_context(TOKEN_A):
            self.api.rotate_set()

        self.assertEqual(
            (
                "POST",
                "/queue/rotate",
                {
                    "context_token": TOKEN_A,
                },
            ),
            self.api.requests[-1],
        )

    def test_missing_context_rejected_locally(self):
        with self.assertRaises(APIError) as error:
            self.api.increment("p1")

        self.assertEqual(
            "invalid_match_context",
            error.exception.code,
        )

        self.assertEqual(
            [],
            self.api.requests,
        )

    def test_invalid_context_rejected_locally(self):
        with match_context("invalid"):
            with self.assertRaises(APIError):
                self.api.increment("p1")

        self.assertEqual(
            [],
            self.api.requests,
        )

    def test_context_cleared_after_operation(self):
        with match_context(TOKEN_A):
            self.api.rotate_set()

        with self.assertRaises(APIError):
            self.api.rotate_set()

        self.assertEqual(
            1,
            len(self.api.requests),
        )

    def test_twitch_does_not_require_context(self):
        self.api.change_twitch_category(
            "Street Fighter 6"
        )

        self.assertEqual(
            (
                "PUT",
                "/twitch/category",
                {
                    "game_name": "Street Fighter 6",
                },
            ),
            self.api.requests[-1],
        )

    def test_twitch_does_not_inherit_context(self):
        with match_context(TOKEN_A):
            self.api.change_twitch_category(
                "Tekken 8"
            )

        self.assertNotIn(
            "context_token",
            self.api.requests[-1][2],
        )

    def test_state_manager_sends_captured_token(self):
        manager = StateManager(self.api)

        manager.refresh(force=True)
        manager._operations.join()

        manager.execute(
            lambda: self.api.increment("p1")
        )

        manager._operations.join()

        self.assertEqual(
            1,
            manager.snapshot()[
                "scoreboard"
            ]["players"][0]["score"],
        )

        self.assertEqual(
            TOKEN_A,
            self.api.requests[-1][2][
                "context_token"
            ],
        )

    def test_server_advance_rejects_stale_operation(self):
        manager = StateManager(self.api)

        manager.refresh(force=True)
        manager._operations.join()

        # Advance the backend without refreshing
        # the plugin's local scoreboard.
        self.api.scoreboard["match"]["id"] = "set-b"

        self.api.scoreboard["match"][
            "context_token"
        ] = TOKEN_B

        errors = []

        manager.execute(
            lambda: self.api.increment("p1"),
            on_error=errors.append,
        )

        manager._operations.join()

        self.assertEqual(
            "active_match_changed",
            errors[-1].code,
        )

        self.assertEqual(
            0,
            self.api.scoreboard["players"][0]["score"],
        )

        self.assertEqual(
            "set-b",
            manager.snapshot()[
                "scoreboard"
            ]["match"]["id"],
        )

        increments = [
            request
            for request in self.api.requests
            if request[1] == "/scoreboard/p1/increment"
        ]

        self.assertEqual(
            1,
            len(increments),
        )

        self.assertEqual(
            TOKEN_A,
            increments[0][2]["context_token"],
        )


if __name__ == "__main__":
    unittest.main()