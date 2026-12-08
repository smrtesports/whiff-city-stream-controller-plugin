from gi.repository import Adw

from .base import WhiffCityAction


class SetTwitchCategory(WhiffCityAction):
    def get_config_rows(self):
        settings = self.get_settings() or {}

        row = Adw.EntryRow(
            title="Twitch category",
        )

        row.set_text(
            settings.get(
                "game_name",
                "",
            )
        )

        row.connect(
            "notify::text",
            self._on_game_changed,
        )

        return [row]

    def _on_game_changed(
        self,
        row,
        *_args,
    ):
        settings = self.get_settings() or {}

        settings["game_name"] = (
            row.get_text().strip()
        )

        self.set_settings(settings)

    def on_key_down(self):
        settings = self.get_settings() or {}

        game_name = settings.get(
            "game_name",
            "",
        ).strip()

        if not game_name:
            self.show_error(duration=2)

            return

        self.manager.change_category(
            game_name,
            on_error=self.report_error,
        )