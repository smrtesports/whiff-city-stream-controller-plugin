import logging
import time

from src.backend.PluginManager.ActionBase import (
    ActionBase,
)

from gi.repository import Adw, GLib, Gtk

from ..api_client import APIError

from ..renderer import (
    offline_display,
    loading_display,
)


logger = logging.getLogger(__name__)


class WhiffCityAction(ActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self._last_revision = -1

    @property
    def manager(self):
        return self.plugin_base.state_manager

    @property
    def api(self):
        return self.plugin_base.api

    def set_image(self, image):
        self.set_media(
            image=image,
            size=1.0,
        )

    def report_error(self, error):
        logger.warning(
            "Whiff City action failed: %s",
            error,
        )

        def show():
            if self.get_is_present():
                self.show_error(duration=3)

            return GLib.SOURCE_REMOVE

        GLib.idle_add(show)

    def execute(
        self,
        operation,
        require_ready=True,
        require_managed=False,
        expected_identity=None,
    ):
        return self.manager.execute(
            operation,

            on_error=self.report_error,

            require_ready=require_ready,

            require_managed=require_managed,

            expected_identity=expected_identity,
        )

    def get_side(self):
        settings = self.get_settings() or {}

        side = settings.get(
            "side",
            "p1",
        )

        return (
            side if side in ("p1", "p2")
            else "p1"
        )

    def get_side_row(self):
        row = Adw.ComboRow(
            title="Player side",
        )

        row.set_model(
            Gtk.StringList.new(
                [
                    "Player 1",
                    "Player 2",
                ]
            )
        )

        row.set_selected(
            0 if self.get_side() == "p1"
            else 1
        )

        row.connect(
            "notify::selected",
            self._on_side_changed,
        )

        return row

    def _on_side_changed(
        self,
        row,
        *_args,
    ):
        settings = self.get_settings() or {}

        settings["side"] = (
            "p1" if row.get_selected() == 0
            else "p2"
        )

        self.set_settings(settings)

        self.on_ready()


class DynamicAction(WhiffCityAction):
    REDRAW_INTERVAL = 5

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self._last_render_at = 0.0
        self._was_present = False

    def on_ready(self):
        self._last_revision = -1
        self._last_render_at = 0.0
        self._was_present = False

        self.plugin_base.register_dynamic_action(self)

    def on_tick(self):
        # Register cached actions as well.
        # Polling is handled centrally by the plugin.
        self.plugin_base.register_dynamic_action(self)

    def refresh_display(self):
        if not self.get_is_present():
            self._was_present = False
            return

        if self.get_state() is None:
            self._was_present = False
            return

        now = time.monotonic()

        force = (
            not self._was_present
            or now - self._last_render_at
                >= self.REDRAW_INTERVAL
        )

        self._was_present = True

        self.redraw(force=force)

    def redraw(self, force=False):
        snapshot = self.manager.snapshot()

        revision = snapshot["revision"]

        if (
            not force
            and revision == self._last_revision
        ):
            return

        if not snapshot["connected"]:
            image = (
                offline_display()
                if snapshot["error"]
                else loading_display()
            )

        else:
            image = self.render(
                snapshot["scoreboard"]
            )

        self.set_image(image)

        self._last_revision = revision
        self._last_render_at = time.monotonic()

    def render(self, scoreboard):
        raise NotImplementedError


class HoldAction(DynamicAction):
    HOLD_SECONDS = 1.0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self._pressed_at = None
        self._pressed_identity = None
        self._pressed_scoreboard = None

    def on_ready(self):
        self._clear_press()

        super().on_ready()

    def on_key_down(self):
        if self._pressed_at is not None:
            return

        snapshot = self.manager.snapshot()

        if not snapshot["connected"]:
            self.report_error(
                APIError(
                    "Scoreboard unavailable"
                )
            )

            return

        scoreboard = snapshot["scoreboard"]

        if not self.can_hold(scoreboard):
            self.report_error(
                APIError(
                    "This action is currently unavailable"
                )
            )

            return

        self._pressed_at = (
            time.monotonic()
        )

        self._pressed_identity = (
            self.manager.match_identity(
                scoreboard
            )
        )

        self._pressed_scoreboard = scoreboard

        self._last_revision = -1

        self.redraw()

    def on_key_up(self):
        if self._pressed_at is None:
            return

        duration = (
            time.monotonic()
            - self._pressed_at
        )

        identity = self._pressed_identity

        scoreboard = self._pressed_scoreboard

        self._clear_press()

        self._last_revision = -1

        self.redraw()

        if duration < self.HOLD_SECONDS:
            return

        if not self.get_is_present():
            return

        if self.manager.current_identity() != identity:
            self.report_error(
                APIError(
                    "The active match changed "
                    "while the button was held",
                    code="active_match_changed",
                )
            )

            return

        self.on_confirmed_hold(
            scoreboard,
            identity,
        )

    def _clear_press(self):
        self._pressed_at = None
        self._pressed_identity = None
        self._pressed_scoreboard = None

    def can_hold(self, scoreboard):
        match = scoreboard.get("match") or {}

        submission = (
            scoreboard.get("submission") or {}
        )

        return (
            match.get("ready", True)
            and not submission.get("pending")
        )

    def is_holding(self):
        return self._pressed_at is not None

    def on_confirmed_hold(
        self,
        scoreboard,
        identity,
    ):
        raise NotImplementedError