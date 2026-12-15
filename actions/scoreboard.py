from gi.repository import Adw, Gtk

from .base import (
    WhiffCityAction,
    DynamicAction,
    HoldAction,
)

from ..renderer import (
    score_adjustment,
    player_display,
    losers_display,
    round_display,
    static_button,
    DARK,
    CLEAR_COLOR,
    SUBMIT_COLOR,
    ERROR_COLOR,
    LOSERS_ACTIVE,
)


def get_match(scoreboard):
    return scoreboard.get("match") or {}


def get_submission(scoreboard):
    return scoreboard.get("submission") or {}


def match_ready(scoreboard):
    match = get_match(scoreboard)

    submission = get_submission(scoreboard)

    return (
        match.get("ready", True)
        and not submission.get("pending")
    )


def managed_match(scoreboard):
    return get_match(scoreboard).get(
        "managed",
        False,
    )


def unavailable_button(title):
    return static_button(
        title,
        background=DARK,
    )


class AdjustScore(DynamicAction):
    def get_increment(self):
        settings = self.get_settings() or {}

        return settings.get(
            "increment",
            True,
        ) is True

    def render(self, scoreboard):
        if not match_ready(scoreboard):
            return unavailable_button(
                f"{self.get_side().upper()}\nLocked"
            )

        return score_adjustment(
            self.get_side(),
            self.get_increment(),
        )

    def get_config_rows(self):
        side_row = self.get_side_row()

        operation_row = Adw.ComboRow(
            title="Operation",
        )

        operation_row.set_model(
            Gtk.StringList.new(
                [
                    "Increment",
                    "Decrement",
                ]
            )
        )

        operation_row.set_selected(
            0 if self.get_increment()
            else 1
        )

        operation_row.connect(
            "notify::selected",
            self._on_operation_changed,
        )

        return [
            side_row,
            operation_row,
        ]

    def _on_operation_changed(
        self,
        row,
        *_args,
    ):
        settings = self.get_settings() or {}

        settings["increment"] = (
            row.get_selected() == 0
        )

        self.set_settings(settings)

        self.on_ready()

    def on_key_down(self):
        side = self.get_side()

        if self.get_increment():
            self.execute(
                lambda: self.api.increment(side)
            )

        else:
            self.execute(
                lambda: self.api.decrement(side)
            )


class PlayerDisplay(DynamicAction):
    def get_config_rows(self):
        return [
            self.get_side_row(),
        ]

    def render(self, scoreboard):
        side = self.get_side()

        index = (
            0 if side == "p1"
            else 1
        )

        match = get_match(scoreboard)

        status = match.get(
            "status",
            "manual",
        )

        if status in (
            "initializing",
            "waiting_entrants",
            "waiting_reset",
            "advancing",
        ):
            return static_button(
                f"{side.upper()}\nWaiting",
                background=DARK,
            )

        player = scoreboard["players"][index]

        return player_display(
            side,
            player,
        )


class ToggleLosers(DynamicAction):
    def get_config_rows(self):
        return [
            self.get_side_row(),
        ]

    def render(self, scoreboard):
        side = self.get_side()

        if not match_ready(scoreboard):
            return unavailable_button(
                f"{side.upper()} Losers\nLocked"
            )

        index = (
            0 if side == "p1"
            else 1
        )

        player = scoreboard["players"][index]

        active = (
            player.get(
                "isLosersBracket",
                False,
            ) is True
        )

        return losers_display(
            side,
            active,
        )

    def on_key_down(self):
        side = self.get_side()

        self.execute(
            lambda: self.api.toggle_losers(side)
        )


class ClearScores(HoldAction):
    def render(self, scoreboard):
        if not match_ready(scoreboard):
            return unavailable_button(
                "Clear Scores\nLocked"
            )

        if self.is_holding():
            return static_button(
                "Hold 1s\nThen Release",
                symbol="0",
                background=CLEAR_COLOR,
            )

        return static_button(
            "Clear Scores\nHold",
            symbol="0",
            background=CLEAR_COLOR,
        )

    def on_confirmed_hold(
        self,
        scoreboard,
        identity,
    ):
        self.execute(
            self.api.clear_scores,
            expected_identity=identity,
        )


class SwapSides(DynamicAction):
    def render(self, scoreboard):
        if not match_ready(scoreboard):
            return unavailable_button(
                "Swap Sides\nLocked"
            )

        return static_button(
            "Swap\nSides",
            symbol="↔",
        )

    def on_key_down(self):
        self.execute(
            self.api.swap_sides
        )


class RoundDisplay(DynamicAction):
    def render(self, scoreboard):
        match = get_match(scoreboard)

        submission = get_submission(
            scoreboard
        )

        status = match.get(
            "status",
            "manual",
        )

        if submission.get("pending"):
            return static_button(
                "Submitting\nResult",
                symbol="...",
                background=LOSERS_ACTIVE,
            )

        if status == "waiting_entrants":
            return static_button(
                "Waiting\nFor Entrants",
                symbol="TBD",
                background=LOSERS_ACTIVE,
            )

        if status == "waiting_reset":
            return static_button(
                "Waiting\nFor Reset",
                symbol="GFR",
                background=LOSERS_ACTIVE,
            )

        if status == "empty":
            return static_button(
                "Queue\nEmpty",
                symbol="!",
                background=LOSERS_ACTIVE,
            )

        if status == "advancing":
            return static_button(
                "Loading\nNext Set",
                symbol="...",
                background=LOSERS_ACTIVE,
            )

        if status == "initializing":
            return static_button(
                "Initializing",
                symbol="...",
                background=DARK,
            )

        if status == "blocked":
            return static_button(
                "Match\nBlocked",
                symbol="!",
                background=ERROR_COLOR,
            )

        if status == "submitting":
            return static_button(
                "Submitting\nResult",
                symbol="...",
                background=LOSERS_ACTIVE,
            )

        return round_display(
            scoreboard.get("game") or {}
        )


class SubmitScore(HoldAction):
    def can_hold(self, scoreboard):
        if not super().can_hold(scoreboard):
            return False

        if not managed_match(scoreboard):
            return False

        match = get_match(scoreboard)

        if not match.get("id"):
            return False

        players = scoreboard["players"]

        left_score = players[0].get(
            "score",
            0,
        )

        right_score = players[1].get(
            "score",
            0,
        )

        return left_score != right_score

    def render(self, scoreboard):
        submission = get_submission(
            scoreboard
        )

        if submission.get("pending"):
            return static_button(
                "Result\nPending",
                symbol="...",
                background=LOSERS_ACTIVE,
            )

        if not self.can_hold(scoreboard):
            return static_button(
                "Submit Score\nLocked",
                background=ERROR_COLOR,
            )

        if self.is_holding():
            return static_button(
                "Hold 1s\nThen Release",
                symbol="✓",
                background=SUBMIT_COLOR,
            )

        return static_button(
            "Submit Score\nHold",
            symbol="✓",
            background=SUBMIT_COLOR,
        )

    def on_confirmed_hold(
        self,
        scoreboard,
        identity,
    ):
        set_id = get_match(
            scoreboard
        ).get("id")

        self.execute(
            lambda: self.api.submit_score(
                set_id
            ),

            require_managed=True,

            expected_identity=identity,
        )


class RotateSet(DynamicAction):
    def can_rotate(self, scoreboard):
        if not managed_match(scoreboard):
            return False

        match = get_match(scoreboard)

        submission = get_submission(
            scoreboard
        )

        if submission.get("pending"):
            return False

        if match.get("grand_final_reset"):
            return False

        status = match.get("status")

        if status not in (
            "playing",
            "waiting_entrants",
        ):
            return False

        if status == "playing":
            players = scoreboard["players"]

            if any(
                player.get("score", 0) != 0
                for player in players
            ):
                return False

        return True

    def render(self, scoreboard):
        if not self.can_rotate(scoreboard):
            return unavailable_button(
                "Rotate Set\nLocked"
            )

        return static_button(
            "Rotate\nSet",
            symbol="↻",
        )

    def on_key_down(self):
        snapshot = self.manager.snapshot()

        scoreboard = snapshot.get(
            "scoreboard"
        )

        if not scoreboard:
            return

        if not self.can_rotate(scoreboard):
            from ..api_client import APIError

            self.report_error(
                APIError(
                    "The current set cannot be rotated"
                )
            )

            return

        self.execute(
            self.api.rotate_set,

            require_ready=False,

            require_managed=True,

            expected_identity=(
                self.manager.match_identity(
                    scoreboard
                )
            ),
        )