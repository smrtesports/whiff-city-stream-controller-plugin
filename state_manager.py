import copy
import logging
import threading
import time

from queue import Queue, Empty, Full

from .api_client import APIError


logger = logging.getLogger(__name__)


class StateManager:
    REFRESH_INTERVAL = 15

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

        self._operations = Queue(maxsize=64)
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
            self._last_refresh = time.monotonic()

            if changed:
                self._revision += 1

    def _disconnect(self, error):
        with self._lock:
            self._connected = False
            self._error = str(error)
            self._revision += 1

    def refresh(self, force=False):
        with self._lock:
            if self._refresh_pending:
                return

            elapsed = (
                time.monotonic()
                - self._last_refresh
            )

            if (
                not force
                and elapsed < self.REFRESH_INTERVAL
            ):
                return

            self._refresh_pending = True
            self._last_refresh = time.monotonic()

        try:
            self._operations.put_nowait(
                ("refresh", None, None)
            )

        except Full:
            with self._lock:
                self._refresh_pending = False

    def execute(self, operation, on_error=None):
        with self._lock:
            if not self._connected:
                if on_error:
                    on_error(
                        APIError("Scoreboard unavailable")
                    )

                return False

        try:
            self._operations.put_nowait(
                ("mutation", operation, on_error)
            )

            return True

        except Full:
            if on_error:
                on_error(
                    APIError("Tournament queue is busy")
                )

            return False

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

    def _notify_error(self, callback, error):
        if callback is None:
            return

        try:
            callback(error)

        except Exception:
            logger.exception(
                "Whiff City error callback failed"
            )

    def _tournament_worker(self):
        while True:
            kind, operation, on_error = (
                self._operations.get()
            )

            try:
                if kind == "refresh":
                    self._update(
                        self.api.get_scoreboard()
                    )

                else:
                    with self._lock:
                        connected = self._connected

                    if not connected:
                        raise APIError(
                            "Scoreboard disconnected"
                        )

                    self._set_busy(True)

                    self._update(
                        operation()
                    )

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

                    # Reconcile after an ambiguous failure.
                    # Never automatically retry a mutation.
                    try:
                        self._update(
                            self.api.get_scoreboard()
                        )

                    except Exception as recovery_error:
                        self._disconnect(
                            recovery_error
                        )

            finally:
                if kind == "refresh":
                    with self._lock:
                        self._refresh_pending = False

                self._set_busy(False)
                self._operations.task_done()

    def _discard_pending_mutations(self):
        while True:
            try:
                kind, _, on_error = (
                    self._operations.get_nowait()
                )

            except Empty:
                break

            if kind == "refresh":
                with self._lock:
                    self._refresh_pending = False

            else:
                self._notify_error(
                    on_error,
                    APIError(
                        "Pending operation cancelled "
                        "after scoreboard error"
                    ),
                )

            self._operations.task_done()

    def _twitch_worker(self):
        while True:
            game_name, on_error = (
                self._twitch_operations.get()
            )

            # If several selections are queued, only
            # send the most recent pending selection.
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