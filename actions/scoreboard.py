from gi.repository import Adw, Gtk

from .base import (
    WhiffCityAction,
    DynamicAction,
)

from ..renderer import (
    score_adjustment,
    player_display,
    losers_display,
    round_display,
    static_button,
    CLEAR_COLOR,
)


class AdjustScore(WhiffCityAction):
    def get_increment(self):
        settings = self.get_settings() or {}

        return settings.get(
            "increment",
            True,
        ) is True

    def on_ready(self):
        self.set_image(
            score_adjustment(
                self.get_side(),
                self.get_increment(),
            )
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


class ClearScores(WhiffCityAction):
    def on_ready(self):
        self.set_image(
            static_button(
                "Clear\nScores",
                symbol="0",
                background=CLEAR_COLOR,
            )
        )

    def on_key_down(self):
        self.execute(
            self.api.clear_scores
        )


class SwapSides(WhiffCityAction):
    def on_ready(self):
        self.set_image(
            static_button(
                "Swap\nSides",
                symbol="↔",
            )
        )

    def on_key_down(self):
        self.execute(
            self.api.swap_sides
        )


class RoundDisplay(DynamicAction):
    def render(self, scoreboard):
        return round_display(
            scoreboard.get("game") or {}
        )