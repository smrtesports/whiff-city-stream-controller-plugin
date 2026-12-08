import json
import re

from contextlib import contextmanager
from contextvars import ContextVar
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


_match_context = ContextVar(
    "whiff_city_match_context",
    default=None,
)


@contextmanager
def match_context(value):
    previous = _match_context.set(value)

    try:
        yield

    finally:
        _match_context.reset(previous)


class APIError(Exception):
    def __init__(
        self,
        message,
        status=None,
        code=None,
    ):
        super().__init__(message)

        self.status = status
        self.code = code


class APIClient:
    def __init__(
        self,
        base_url="http://127.0.0.1:4567",
        timeout=30,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(
        self,
        method,
        path,
        payload=None,
    ):
        url = (
            f"{self.base_url}/"
            f"{path.lstrip('/')}"
        )

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        body = None

        if payload is not None:
            body = json.dumps(payload).encode(
                "utf-8"
            )

        request = Request(
            url=url,
            data=body,
            headers=headers,
            method=method,
        )

        try:
            with urlopen(
                request,
                timeout=self.timeout,
            ) as response:
                data = json.loads(
                    response.read().decode(
                        "utf-8"
                    )
                )

        except HTTPError as error:
            try:
                data = json.loads(
                    error.read().decode(
                        "utf-8"
                    )
                )

                if not isinstance(data, dict):
                    raise ValueError(
                        "Invalid error response"
                    )

                message = data.get(
                    "message",
                    str(error),
                )

                code = data.get("code")

            except (
                ValueError,
                UnicodeError,
            ):
                message = str(error)
                code = None

            raise APIError(
                message,
                status=error.code,
                code=code,
            ) from error

        except (
            URLError,
            TimeoutError,
            OSError,
        ) as error:
            raise APIError(
                "Unable to connect to Whiff City API",
                code="connection_failed",
            ) from error

        except (
            ValueError,
            UnicodeError,
        ) as error:
            raise APIError(
                "Invalid API response",
                code="invalid_response",
            ) from error

        if not isinstance(data, dict):
            raise APIError(
                "Unexpected API response",
                code="invalid_response",
            )

        if data.get("status") != "success":
            raise APIError(
                data.get(
                    "message",
                    "API request failed",
                ),
                code=data.get("code"),
            )

        return data

    def _protected_request(
        self,
        path,
        payload=None,
    ):
        token = _match_context.get()

        if (
            not isinstance(token, str)
            or re.fullmatch(
                r"[a-f0-9]{64}",
                token,
            ) is None
        ):
            raise APIError(
                "A valid match context is required",
                code="invalid_match_context",
            )

        body = dict(payload or {})

        body["context_token"] = token

        return self.request(
            "POST",
            path,
            body,
        )

    def get_scoreboard(self):
        return self.request(
            "GET",
            "/scoreboard",
        )

    def get_cached_scoreboard(self):
        return self.request(
            "GET",
            "/scoreboard/cached",
        )

    def increment(self, side):
        return self._protected_request(
            f"/scoreboard/{side}/increment"
        )

    def decrement(self, side):
        return self._protected_request(
            f"/scoreboard/{side}/decrement"
        )

    def toggle_losers(self, side):
        return self._protected_request(
            f"/scoreboard/{side}/losers/toggle"
        )

    def clear_scores(self):
        return self._protected_request(
            "/scoreboard/clear"
        )

    def swap_sides(self):
        return self._protected_request(
            "/scoreboard/swap"
        )

    def change_twitch_category(
        self,
        game_name,
    ):
        return self.request(
            "PUT",
            "/twitch/category",
            {
                "game_name": game_name,
            },
        )

    def submit_score(self, set_id):
        if not isinstance(set_id, str) or not set_id:
            raise APIError(
                "A Start.gg set ID is required",
                code="invalid_set_id",
            )

        return self._protected_request(
            "/queue/submit",
            {
                "set_id": set_id,
            },
        )

    def rotate_set(self):
        return self._protected_request(
            "/queue/rotate"
        )

    def refresh_queue(self):
        return self.request(
            "POST",
            "/queue/refresh",
            {},
        )

    def reconcile_submission(self):
        return self.request(
            "POST",
            "/queue/reconcile",
            {},
        )