from html import escape

import streamlit as st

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


def _render_slot(slot: str, saved: str, other: str) -> str:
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
    return selected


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

    with st.container(key="selection_workspace"):
        left, right = st.columns(2)
        with left:
            first = _render_slot("first", first, second)
        with right:
            second = _render_slot("second", second, first)
        _store_selection_query_params(first, second)
        first_profile = POKEMON.get(first)
        with st.container(key="selection_actions"):
            configure_col, chat_col = st.columns(2, gap="small")
            with configure_col:
                if st.button(
                    "ポケモンの型を設定する",
                    key="configure_first_build",
                    use_container_width=True,
                    disabled=first_profile is None,
                ):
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
                conversation = create_pokemon_conversation(store, (first, partner))
            except ConversationError as error:
                st.error(str(error))
                return
            open_conversation(conversation["id"], opening_for=store.user_id)


def render() -> None:
    configure_page("推しポケラボ | ポケモン選択", "pokemon.css")
    store = require_conversation_store()
    mount_tooltips()
    render_sidebar(store)
    _render_selection_workspace(store)


render()
