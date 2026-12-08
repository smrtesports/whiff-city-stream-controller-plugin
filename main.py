from src.backend.PluginManager.PluginBase import (
    PluginBase,
)

from src.backend.PluginManager.ActionHolder import (
    ActionHolder,
)

from src.backend.PluginManager.ActionInputSupport import (
    ActionInputSupport,
)

from src.backend.DeckManagement.InputIdentifier import (
    Input,
)

from gi.repository import Adw

from .api_client import APIClient
from .state_manager import StateManager

from .actions.scoreboard import (
    AdjustScore,
    PlayerDisplay,
    ToggleLosers,
    ClearScores,
    SwapSides,
    RoundDisplay,
    SubmitScore,
    RotateSet,
)

from .actions.twitch import (
    SetTwitchCategory,
)


class WhiffCityPlugin(PluginBase):
    VERSION = "0.2.0"

    DEFAULT_API_URL = (
        "http://127.0.0.1:4567"
    )

    def __init__(self):
        super().__init__()

        settings = self.get_settings() or {}

        api_url = settings.get(
            "api_url",
            self.DEFAULT_API_URL,
        )

        self.api = APIClient(
            base_url=api_url
        )

        self.state_manager = StateManager(
            self.api
        )

        self.has_plugin_settings = True

        actions = [
            (
                AdjustScore,
                "AdjustScore",
                "Adjust Score",
            ),
            (
                PlayerDisplay,
                "PlayerDisplay",
                "Player Display",
            ),
            (
                ToggleLosers,
                "ToggleLosers",
                "Toggle Losers",
            ),
            (
                ClearScores,
                "ClearScores",
                "Clear Scores",
            ),
            (
                SwapSides,
                "SwapSides",
                "Swap Sides",
            ),
            (
                RoundDisplay,
                "RoundDisplay",
                "Round Display",
            ),
            (
                SubmitScore,
                "SubmitScore",
                "Submit Score",
            ),
            (
                RotateSet,
                "RotateSet",
                "Rotate Set",
            ),
            (
                SetTwitchCategory,
                "SetTwitchCategory",
                "Set Twitch Category",
            ),
        ]

        for action_class, suffix, name in actions:
            holder = ActionHolder(
                plugin_base=self,

                action_base=action_class,

                action_id_suffix=suffix,

                action_name=name,

                action_support={
                    Input.Key:
                        ActionInputSupport.SUPPORTED,

                    Input.Dial:
                        ActionInputSupport.UNSUPPORTED,

                    Input.Touchscreen:
                        ActionInputSupport.UNSUPPORTED,
                },
            )

            self.add_action_holder(holder)

        self.register(
            plugin_name="Whiff City",

            github_repo=(
                "https://github.com/catielanier/"
                "whiff-city-stream-controller-plugin"
            ),

            plugin_version=self.VERSION,

            app_version="1.5.0-beta.14",
        )

    def get_settings_area(self):
        group = Adw.PreferencesGroup(
            title="Whiff City API",
        )

        row = Adw.EntryRow(
            title="API URL",
        )

        settings = self.get_settings() or {}

        row.set_text(
            settings.get(
                "api_url",
                self.DEFAULT_API_URL,
            )
        )

        row.connect(
            "notify::text",
            self._on_api_url_changed,
        )

        group.add(row)

        group.add(
            Adw.ActionRow(
                title="Configuration changes",

                subtitle=(
                    "Restart StreamController "
                    "after changing the API URL."
                ),
            )
        )

        return group

    def _on_api_url_changed(
        self,
        row,
        *_args,
    ):
        settings = self.get_settings() or {}

        settings["api_url"] = (
            row.get_text().strip()
            or self.DEFAULT_API_URL
        )

        self.set_settings(settings)