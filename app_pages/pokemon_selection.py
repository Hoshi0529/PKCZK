from html import escape
import re

import streamlit as st

from back.build_presets import (
    BuildPresetError,
    list_all_build_presets,
    preset_build_for_pokemon,
    preset_pokemon_names,
)
from back.conversations import ConversationError, ConversationStore
from ui.chat_session import (
    create_pokemon_conversation,
    open_conversation,
    require_conversation_store,
)
from ui.tooltips import mount_tooltips, pokemon_tip
from ui.layout import configure_page
from ui.pokemon_catalog import POKEMON, pokemon_image_url, pokemon_selection_conflicts
from ui.sidebar import render_sidebar
from ui.type_icons import type_badges

PLACEHOLDER = "選択してください"
SELECTION_LIST_KEY = "new_advice_pokemon_list"
SELECTION_INDEX = {"first": 0, "second": 1}


def _saved_selection(slot: str) -> str:
    query_name = st.query_params.get(f"{slot}_pokemon")
    if query_name in POKEMON:
        return query_name
    saved_list = st.session_state.get(SELECTION_LIST_KEY)
    name = None
    index = SELECTION_INDEX[slot]
    if isinstance(saved_list, list) and len(saved_list) > index:
        name = saved_list[index]
    if name not in POKEMON:
        name = st.session_state.get(
            f"new_advice_{slot}_pokemon",
            st.session_state.get(f"{slot}_pokemon_select"),
        )
    return name if name in POKEMON else PLACEHOLDER


def _store_selection(slot: str, name: str) -> None:
    index = SELECTION_INDEX[slot]
    saved_list = st.session_state.get(SELECTION_LIST_KEY)
    if not isinstance(saved_list, list) or len(saved_list) != 2:
        saved_list = [PLACEHOLDER, PLACEHOLDER]
    else:
        saved_list = list(saved_list)
    saved_list[index] = name
    st.session_state[SELECTION_LIST_KEY] = saved_list
    st.session_state[f"new_advice_{slot}_pokemon"] = name
    if name in POKEMON:
        st.query_params[f"{slot}_pokemon"] = name
    elif f"{slot}_pokemon" in st.query_params:
        del st.query_params[f"{slot}_pokemon"]


def _store_selection_query_params(first: str, second: str) -> None:
    for slot, name in (("first", first), ("second", second)):
        if name in POKEMON:
            st.query_params[f"{slot}_pokemon"] = name
        elif f"{slot}_pokemon" in st.query_params:
            del st.query_params[f"{slot}_pokemon"]


def _selected_slot_preset(
    slot: str, pokemon_name: str, presets: list[dict]
) -> dict | None:
    state_key = f"selection_{slot}_preset_id"
    species_key = f"selection_{slot}_preset_species"
    applied_key = f"selection_{slot}_preset_applied_id"
    query_key = f"{slot}_preset"
    if pokemon_name not in POKEMON:
        st.session_state.pop(state_key, None)
        st.session_state.pop(species_key, None)
        st.session_state.pop(applied_key, None)
        if query_key in st.query_params:
            del st.query_params[query_key]
        return None

    previous_species = st.session_state.get(species_key)
    if previous_species != pokemon_name:
        st.session_state[species_key] = pokemon_name
        st.session_state.pop(state_key, None)
        st.session_state.pop(applied_key, None)
        if previous_species and query_key in st.query_params:
            del st.query_params[query_key]

    preset_ids = [preset["id"] for preset in presets]
    query_id = st.query_params.get(query_key, "")
    selected_id = st.session_state.get(state_key, "")
    if selected_id not in preset_ids:
        selected_id = query_id if query_id in preset_ids else ""
        st.session_state[state_key] = selected_id
    selected = next(
        (
            preset for preset in presets
            if preset["id"] == selected_id and pokemon_name in preset_pokemon_names(preset)
        ),
        None,
    )
    if selected is None:
        selected_id = ""
        st.session_state[state_key] = ""
        st.session_state.pop(applied_key, None)
        if query_key in st.query_params:
            del st.query_params[query_key]
    else:
        if st.session_state.get(applied_key) != selected_id:
            _apply_selection_presets([(pokemon_name, selected)])
            st.session_state[applied_key] = selected_id
    if selected:
        st.caption(f"選択中の型：{selected['name']}")
    return selected


@st.dialog("プリセットから選ぶ")
def _choose_build_presets_dialog(presets: list[dict]) -> None:
    if not presets:
        st.info("保存済みプリセットはありません。")
        return
    preset_ids = [preset["id"] for preset in presets]
    widget_key = "selection_global_preset_id"
    if st.session_state.get(widget_key, "") not in ["", *preset_ids]:
        st.session_state[widget_key] = ""
    st.selectbox(
        "保存済みプリセット",
        ["", *preset_ids],
        key=widget_key,
        format_func=lambda preset_id: (
            "プリセットを選択"
            if not preset_id
            else next(
                f"{'・'.join(preset_pokemon_names(row))}：{row['name']}"
                for row in presets
                if row["id"] == preset_id
            )
        ),
    )
    st.caption("プリセットを選んでから、反映ボタンを押してください。")
    if st.button(
        "選択したプリセットを反映",
        type="primary",
        use_container_width=True,
        disabled=not st.session_state.get(widget_key),
    ):
        _apply_global_selection_preset(presets)
        st.rerun(scope="app")


def _apply_global_selection_preset(presets: list[dict]) -> None:
    preset_id = st.session_state.get("selection_global_preset_id", "")
    preset = next((row for row in presets if row["id"] == preset_id), None)
    if not preset:
        return
    preset_names = [name for name in preset_pokemon_names(preset) if name in POKEMON][:2]
    if not preset_names:
        return

    selected_names = list(preset_names)
    if len(preset_names) == 1:
        current_first = _saved_selection("first")
        current_second = _saved_selection("second")
        if current_first == preset_names[0]:
            selected_names.append(current_second)
        elif current_second == preset_names[0]:
            selected_names.insert(0, current_first)

    slot_names = [
        selected_names[0],
        selected_names[1] if len(selected_names) > 1 else PLACEHOLDER,
    ]
    for slot, pokemon_name in zip(("first", "second"), slot_names):
        st.session_state[f"{slot}_pokemon_select"] = pokemon_name
        _store_selection(slot, pokemon_name)
        if pokemon_name in POKEMON and pokemon_name in preset_names:
            st.session_state[f"selection_{slot}_preset_id"] = preset_id
            st.session_state[f"selection_{slot}_preset_species"] = pokemon_name
            st.session_state[f"selection_{slot}_preset_applied_id"] = preset_id
            st.query_params[f"{slot}_preset"] = preset_id
        else:
            st.session_state.pop(f"selection_{slot}_preset_id", None)
            st.session_state.pop(f"selection_{slot}_preset_species", None)
            st.session_state.pop(f"selection_{slot}_preset_applied_id", None)
            if f"{slot}_preset" in st.query_params:
                del st.query_params[f"{slot}_preset"]

    _apply_selection_presets([(name, preset) for name in preset_names])


def _apply_selection_presets(
    selected: list[tuple[str, dict | None]],
) -> dict[str, dict]:
    builds = st.session_state.setdefault("pokemon_builds", {})
    selected_builds: dict[str, dict] = {}
    for pokemon_name, preset in selected:
        if not preset:
            continue
        raw_build = preset_build_for_pokemon(preset, pokemon_name)
        if not isinstance(raw_build, dict):
            continue
        build = {
            field: raw_build[field]
            for field in ("nature", "ability", "item", "stat_points", "moves")
            if field in raw_build
        }
        if isinstance(build.get("moves"), list):
            build["moves"] = [
                move for move in build["moves"] if move != "指定しない"
            ]
        builds[pokemon_name] = build
        selected_builds[pokemon_name] = build
        slug = re.sub(r"\W+", "_", pokemon_name).strip("_")
        prefix = f"pokemon_build_{slug}_"
        for key in list(st.session_state):
            if key.startswith(prefix):
                st.session_state.pop(key, None)
    st.session_state["pokemon_builds"] = builds
    return selected_builds


def _render_slot(
    slot: str, saved: str, other: str, presets: list[dict]
) -> tuple[str, dict | None]:
    label = "1匹目（必須）" if slot == "first" else "2匹目（任意）"
    options = [PLACEHOLDER] + [
        name for name in POKEMON
        if name != other and not pokemon_selection_conflicts(name, other)
    ]
    with st.container(key=f"selection_{slot}_panel"):
        selected = st.selectbox(
            label, options, index=options.index(saved), key=f"{slot}_pokemon_select"
        )
        _store_selection(slot, selected)
        profile = POKEMON.get(selected)
        if profile:
            image_url = pokemon_image_url(selected, profile["image"])
            artwork = (
                f'<img src="{escape(image_url, quote=True)}" alt="{escape(selected)}">'
                if image_url else "画像未登録"
            )
            badges = type_badges(profile["type"])
            preview = (
                f'<h2>{pokemon_tip(selected, profile)}</h2>'
                f'<div class="selection-types">{badges}</div>'
                f'<div class="selection-art">{artwork}</div>'
            )
        else:
            preview = '<p>ポケモンを選ぶとここに表示されます。</p>'
        st.markdown(
            f'<div class="selection-preview">{preview}</div>', unsafe_allow_html=True
        )
        selected_preset = _selected_slot_preset(slot, selected, presets)
    return selected, selected_preset


@st.fragment
def _render_selection_workspace(store: ConversationStore) -> None:
    st.markdown(
        '<h1 class="page-title">相談する相棒を選ぼう。</h1>'
        '<p class="page-description">名前を入力して検索できます。1匹から最大6匹まで選択可能です。</p>',
        unsafe_allow_html=True,
    )
    first = _saved_selection("first")
    second = _saved_selection("second")
    if first != PLACEHOLDER and (first == second or pokemon_selection_conflicts(first, second)):
        second = PLACEHOLDER
        st.session_state["second_pokemon_select"] = second
        _store_selection("second", second)
    try:
        presets = list_all_build_presets(store.client, store.user_id)
    except BuildPresetError as error:
        presets = []
        st.error(str(error))

    with st.container(key="selection_workspace"):
        left, right = st.columns(2)
        with left:
            first, first_preset = _render_slot("first", first, second, presets)
        with right:
            second, second_preset = _render_slot("second", second, first, presets)
        _store_selection_query_params(first, second)
        first_profile = POKEMON.get(first)
        with st.container(key="selection_actions"):
            configure_col, preset_col, chat_col = st.columns(3, gap="small")
            with configure_col:
                if st.button(
                    "ポケモンの型を設定する",
                    key="configure_first_build",
                    use_container_width=True,
                    disabled=first_profile is None,
                ):
                    _apply_selection_presets(
                        [(first, first_preset), (second, second_preset)]
                    )
                    image_url = pokemon_image_url(first, first_profile["image"])
                    st.session_state.pokemon_detail_target = first
                    st.session_state.pokemon_detail_profile = {
                        **first_profile,
                        "image": image_url,
                    }
                    st.session_state.pokemon_detail_slot = "first"
                    detail_params = {
                        "first_pokemon": first,
                        "detail_pokemon": first,
                        "detail_slot": "first",
                    }
                    if second in POKEMON:
                        detail_params["second_pokemon"] = second
                    st.switch_page(
                        "app_pages/pokemon_detail.py",
                        query_params=detail_params,
                    )
            with preset_col:
                if st.button(
                    "プリセットから選ぶ",
                    key="choose_build_presets",
                    use_container_width=True,
                    disabled=not presets,
                    help="1匹目と2匹目の型を選んでまとめて反映します。",
                ):
                    _choose_build_presets_dialog(presets)
            with chat_col:
                chat_clicked = st.button(
                    "相談",
                    type="primary",
                    use_container_width=True,
                    key="continue_button",
                    disabled=first == PLACEHOLDER,
                )
        if chat_clicked:
            partner = "" if second == PLACEHOLDER else second
            try:
                selected_builds = _apply_selection_presets(
                    [(first, first_preset), (partner, second_preset)]
                )
                conversation = create_pokemon_conversation(
                    store, (first, partner), builds=selected_builds
                )
            except ConversationError as error:
                st.error(str(error))
                return
            open_conversation(conversation["id"], opening_for=store.user_id)
        st.session_state.pop("selection_preset_notice", None)


def render() -> None:
    configure_page("推しポケラボ | ポケモン選択", "pokemon.css")
    store = require_conversation_store()
    mount_tooltips()
    render_sidebar(store)
    _render_selection_workspace(store)


render()
