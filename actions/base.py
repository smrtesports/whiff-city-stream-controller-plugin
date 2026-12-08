import logging

from src.backend.PluginManager.ActionBase import (
    ActionBase,
)

from gi.repository import Adw, GLib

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

    def execute(self, operation):
        self.manager.execute(
            operation,
            on_error=self.report_error,
        )

    def get_side(self):
        settings = self.get_settings() or {}

        side = settings.get("side", "p1")

        return (
            side if side in ("p1", "p2")
            else "p1"
        )

    def get_side_row(self):
        row = Adw.ComboRow(
            title="Player side",
        )

        from gi.repository import Gtk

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

    def _on_side_changed(self, row, *_args):
        settings = self.get_settings() or {}

        settings["side"] = (
            "p1" if row.get_selected() == 0
            else "p2"
        )

        self.set_settings(settings)

        self.on_ready()


class DynamicAction(WhiffCityAction):
    def on_ready(self):
        self._last_revision = -1

        self.manager.refresh()

        self.redraw()

    def on_tick(self):
        self.manager.refresh()

        self.redraw()

    def redraw(self):
        snapshot = self.manager.snapshot()

        revision = snapshot["revision"]

        if revision == self._last_revision:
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

    def render(self, scoreboard):
        raise NotImplementedError