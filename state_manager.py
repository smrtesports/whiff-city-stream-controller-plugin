import copy
import logging
import threading
import time

from queue import Queue, Empty, Full

from .api_client import APIError


logger = logging.getLogger(__name__)


class StateManager:
    REFRESH_INTERVAL = 5
    RECOVERY_INTERVAL = 2
    MAX_OPERATIONS = 64

    def __init__(self, api):
        self.api = api

        self._lock = threading.RLock()

        self._scoreboard = None
        self._connected = False
        self._error = None
        self._revision = 0

        self._busy = False
        self._refresh_pending = False

        self._last_refresh = 0.0

        self._operations = Queue(
            maxsize=self.MAX_OPERATIONS
        )

        self._twitch_operations = Queue()

        self._tournament_thread = threading.Thread(
            target=self._tournament_worker,
            name="whiff-city-tournament",
            daemon=True,
        )

        self._twitch_thread = threading.Thread(
            target=self._twitch_worker,
            name="whiff-city-twitch",
            daemon=True,
        )

        self._tournament_thread.start()
        self._twitch_thread.start()

    def snapshot(self):
        with self._lock:
            return {
                "connected": self._connected,

                "scoreboard": copy.deepcopy(
                    self._scoreboard
                ),

                "error": self._error,
                "revision": self._revision,
                "busy": self._busy,
            }

    @staticmethod
    def match_identity(scoreboard):
        if not scoreboard:
            return None

        match = scoreboard.get("match") or {}

        return (
            scoreboard.get("scoreboard_id"),
            scoreboard.get("tournament_url"),
            scoreboard.get("stream_name"),
            bool(match.get("managed")),
            match.get("id") or None,
        )

    def current_identity(self):
        with self._lock:
            return self.match_identity(
                self._scoreboard
            )

    def _update(self, scoreboard):
        players = scoreboard.get("players")

        if (
            not isinstance(players, list)
            or len(players) != 2
            or not all(
                isinstance(player, dict)
                for player in players
            )
        ):
            raise APIError(
                "Invalid scoreboard response",
                code="invalid_scoreboard",
            )

        with self._lock:
            changed = (
                self._scoreboard != scoreboard
                or not self._connected
                or self._error is not None
            )

            self._scoreboard = copy.deepcopy(
                scoreboard
            )

            self._connected = True
            self._error = None

            self._last_refresh = (
                time.monotonic()
            )

            if changed:
                self._revision += 1

    def _disconnect(self, error):
        with self._lock:
            changed = (
                self._connected
                or self._error != str(error)
            )

            self._connected = False
            self._error = str(error)

            if changed:
                self._revision += 1

    def refresh(self, force=False):
        with self._lock:
            if self._refresh_pending:
                return

            interval = (
                self.REFRESH_INTERVAL
                if self._connected
                else self.RECOVERY_INTERVAL
            )

            elapsed = (
                time.monotonic()
                - self._last_refresh
            )

            if not force and elapsed < interval:
                return

            self._refresh_pending = True

            self._last_refresh = (
                time.monotonic()
            )

        try:
            self._operations.put_nowait(
                {
                    "kind": "refresh",
                }
            )

        except Full:
            with self._lock:
                self._refresh_pending = False

    def execute(
        self,
        operation,
        on_error=None,
        require_ready=True,
        require_managed=False,
        expected_identity=None,
    ):
        error = None

        with self._lock:
            scoreboard = self._scoreboard

            if not self._connected or not scoreboard:
                error = APIError(
                    "Scoreboard unavailable",
                    code="scoreboard_unavailable",
                )

            else:
                identity = self.match_identity(
                    scoreboard
                )

                if (
                    expected_identity is not None
                    and identity != expected_identity
                ):
                    error = APIError(
                        "The active match has changed",
                        code="active_match_changed",
                    )

                else:
                    error = self._validate_operation(
                        scoreboard,
                        require_ready,
                        require_managed,
                    )

            if error is None:
                item = {
                    "kind": "mutation",
                    "operation": operation,
                    "on_error": on_error,

                    "identity": identity,

                    "require_ready":
                        require_ready,

                    "require_managed":
                        require_managed,
                }

                try:
                    self._operations.put_nowait(
                        item
                    )

                    return True

                except Full:
                    error = APIError(
                        "Tournament queue is busy",
                        code="operation_queue_full",
                    )

        self._notify_error(
            on_error,
            error,
        )

        return False

    def _validate_operation(
        self,
        scoreboard,
        require_ready,
        require_managed,
    ):
        match = scoreboard.get("match") or {}

        submission = (
            scoreboard.get("submission") or {}
        )

        if submission.get("pending"):
            return APIError(
                "A result is awaiting confirmation",
                code="submission_pending",
            )

        if require_managed and not match.get(
            "managed"
        ):
            return APIError(
                "Automatic tournament management is disabled",
                code="queue_manager_unavailable",
            )

        if require_ready and not match.get(
            "ready",
            True,
        ):
            return APIError(
                "No playable match is loaded",
                code="no_active_match",
            )

        if match.get("status") in (
            "blocked",
            "submitting",
        ):
            return APIError(
                "Tournament controls are locked",
                code="tournament_controls_locked",
            )

        return None

    def change_category(
        self,
        game_name,
        on_error=None,
    ):
        self._twitch_operations.put(
            (game_name, on_error)
        )

    def _set_busy(self, value):
        with self._lock:
            if self._busy != value:
                self._busy = value
                self._revision += 1

    def _notify_error(
        self,
        callback,
        error,
    ):
        if callback is None:
            return

        try:
            callback(error)

        except Exception:
            logger.exception(
                "Whiff City error callback failed"
            )

    def _validate_queued_operation(self, item):
        with self._lock:
            if not self._connected:
                return APIError(
                    "Scoreboard disconnected",
                    code="scoreboard_unavailable",
                )

            scoreboard = self._scoreboard

            identity = self.match_identity(
                scoreboard
            )

            if identity != item["identity"]:
                return APIError(
                    "Operation cancelled because "
                    "the active match changed",
                    code="active_match_changed",
                )

            return self._validate_operation(
                scoreboard,
                item["require_ready"],
                item["require_managed"],
            )

    def _tournament_worker(self):
        while True:
            item = self._operations.get()

            kind = item["kind"]

            on_error = item.get(
                "on_error"
            )

            try:
                if kind == "refresh":
                    self._update(
                        self.api.get_scoreboard()
                    )

                    continue

                validation_error = (
                    self._validate_queued_operation(
                        item
                    )
                )

                if validation_error:
                    self._notify_error(
                        on_error,
                        validation_error,
                    )

                    continue

                self._set_busy(True)

                result = item["operation"]()

                self._update(result)

                if result.get(
                    "advancement_pending"
                ):
                    logger.warning(
                        "Result confirmed, but "
                        "advancement remains pending: %s",
                        result.get(
                            "advancement_error"
                        ),
                    )

                    self.refresh(force=True)

            except Exception as error:
                logger.warning(
                    "Tournament operation failed: %s",
                    error,
                )

                self._disconnect(error)

                self._notify_error(
                    on_error,
                    error,
                )

                if kind == "mutation":
                    self._discard_pending_mutations()

                    self._recover_scoreboard()

            finally:
                if kind == "refresh":
                    with self._lock:
                        self._refresh_pending = False

                self._set_busy(False)

                self._operations.task_done()

    def _recover_scoreboard(self):
        try:
            self._update(
                self.api.get_scoreboard()
            )

        except Exception as error:
            self._disconnect(error)

    def _discard_pending_mutations(self):
        while True:
            try:
                item = (
                    self._operations.get_nowait()
                )

            except Empty:
                break

            if item["kind"] == "refresh":
                with self._lock:
                    self._refresh_pending = False

            else:
                self._notify_error(
                    item.get("on_error"),

                    APIError(
                        "Pending operation cancelled "
                        "after scoreboard error",
                        code="operation_cancelled",
                    ),
                )

            self._operations.task_done()

    def _twitch_worker(self):
        while True:
            game_name, on_error = (
                self._twitch_operations.get()
            )

            while True:
                try:
                    next_game, next_callback = (
                        self._twitch_operations
                        .get_nowait()
                    )

                except Empty:
                    break

                self._twitch_operations.task_done()

                game_name = next_game
                on_error = next_callback

            try:
                self.api.change_twitch_category(
                    game_name
                )

                logger.info(
                    "Twitch category changed to %s",
                    game_name,
                )

            except Exception as error:
                logger.warning(
                    "Twitch category change failed: %s",
                    error,
                )

                self._notify_error(
                    on_error,
                    error,
                )

            finally:
                self._twitch_operations.task_done()