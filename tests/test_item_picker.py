from unittest import TestCase
from unittest.mock import patch

from ui.item_picker import image_selectbox


class ItemPickerTest(TestCase):
    def test_selected_state_is_synced_before_component_rerender(self):
        session_state = {}

        def mount_component(**kwargs):
            session_state[kwargs["key"]] = {"selected": "きあいのタスキ"}
            kwargs["on_selected_change"]()
            return {"selected": "きあいのタスキ"}

        with (
            patch("ui.item_picker.st.session_state", session_state),
            patch("ui.item_picker._get_component") as get_component,
        ):
            get_component.return_value.side_effect = mount_component
            selected = image_selectbox(
                "持ち物",
                ["選択してください", "きあいのタスキ"],
                "選択してください",
                {},
                key="pokemon_build_test_item",
            )

        self.assertEqual(selected, "きあいのタスキ")
        self.assertEqual(session_state["pokemon_build_test_item"], "きあいのタスキ")
        call_args = get_component.return_value.call_args.kwargs
        self.assertEqual(call_args["default"], {"selected": "選択してください"})
        self.assertIn("on_selected_change", call_args)
