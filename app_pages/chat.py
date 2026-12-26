from contextlib import closing
from dataclasses import dataclass
from html import escape
from uuid import uuid4

import streamlit as st

from back.conversations import ConversationError, ConversationStore, conversation_id_from_url
from back.groq_chat import ChatError, ReplyPokemon, stream_reply
from back.move_stats import move_showdown_id
from back.pokemon_metadata import fetch_species_metadata
from ui.analysis_cards import analysis_html
from ui.battle_data import SHOWDOWN_IDS
from ui.chat_card_panel import mount_chat_card_panel
from ui.chat_session import require_conversation_store
from ui.item_icons import item_icon_data_url
from ui.tooltips import entity_tip, mount_tooltips, pokemon_tip
from ui.layout import configure_page
from ui.pokemon_catalog import (
    ABILITY_SHOWDOWN_IDS,
    ITEM_SHOWDOWN_IDS,
    POKEMON,
    pokemon_image_url,
)
from ui.pokemon_stats import calculate_champions_stats, metadata_stats
from ui.move_display import move_display
from ui.type_icons import type_badges
from ui.pokemon_types import STAT_NAMES, PokemonBuild, PokemonBuildMap, PokemonProfile
from ui.sidebar import render_sidebar


POKEMON_ART = {
    "ピカチュウ": ("でんき", "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/25.png"),
    "ガブリアス": ("ドラゴン / じめん", "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/445.png"),
    "マリル": ("みず / フェアリー", "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/183.png"),
    "ルカリオ": ("かくとう / はがね", "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/448.png"),
    "イーブイ": ("ノーマル", "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/133.png"),
}


def _pokemon_profile(pokemon_name: str) -> PokemonProfile:
    pokemon_type, fallback_image = POKEMON_ART.get(pokemon_name, ("", ""))
    profile = POKEMON.get(pokemon_name) or {
        "number": "", "type": pokemon_type, "image": "", "description": "", "color": "#237b61",
    }
    return {**profile, "image": pokemon_image_url(pokemon_name, profile["image"] or fallback_image)}


@st.cache_data(ttl=86400, show_spinner=False)
def _chat_species_stats(pokemon_name: str) -> list[int]:
    showdown_id = SHOWDOWN_IDS.get(pokemon_name)
    return metadata_stats(fetch_species_metadata(showdown_id), []) if showdown_id else []


def _stat_meters(pokemon_name: str, build: PokemonBuild) -> str:
    totals = build.get("actual_stats", {})
    baseline = build.get("untrained_stats", {})
    points = build.get("stat_points")
    if totals and not baseline and (points is None or any(points.values())):
        base = _chat_species_stats(pokemon_name)
        if base:
            baseline = calculate_champions_stats(base, {}, build.get("nature", ""))
    rows = []
    for stat in STAT_NAMES:
        if stat not in totals:
            continue
        value = totals[stat]
        low, high, limit = (150, 190, 350) if stat == "HP" else (100, 150, 300)
        color = "low" if value < low else "high" if value >= high else "medium"
        filled = max(0, min(value, limit))
        before = max(0, min(baseline.get(stat, value), filled))
        allocated = points.get(stat, 0) if points is not None else None
        allocation = f"+{allocated}pt" if type(allocated) is int and allocated >= 0 else "—"
        rows.append(
            f'<div class="chat-stat-row"><span>{stat}</span>'
            f'<div class="chat-stat-track {color}" aria-hidden="true">'
            f'<span style="width:{before / limit:.4%}"></span>'
            f'<span style="width:{(filled - before) / limit:.4%}"></span></div>'
            f'<strong>{value}</strong>'
            f'<span class="chat-stat-points">{allocation}</span></div>'
        )
    return "".join(rows) if rows else "<p>未設定</p>"


def _build_moves(moves: list[str]) -> str:
    items = []
    for name in moves:
        if not name or name == "指定しない":
            continue
        move = move_display(name)
        type_icon = (
            f'<img class="chat-move-type" src="{move.type_icon}" alt="{escape(move.type_name)}">'
            if move.type_icon else ""
        )
        category_icon = f'<img src="{move.category_icon}" alt="">' if move.category_icon else ""
        details = "".join(f"<span>{escape(detail)}</span>" for detail in move.details)
        tags = "".join(f"<span>{escape(tag)}</span>" for tag in move.tags or ())
        tag_group = f'<span class="chat-move-tags">{tags}</span>' if tags else ""
        items.append(
            f'<li class="chat-build-move">{type_icon}<div class="chat-move-content">'
            f'<div class="chat-move-heading"><strong>{entity_tip("moves", name)}</strong>{tag_group}</div>'
            f'<div class="chat-move-details"><span class="chat-move-category">'
            f'{category_icon}{escape(move.category)}</span>{details}</div></div></li>'
        )
    if not items:
        return "<p>技は未設定</p>"
    return f'<ul class="chat-build-moves">{"".join(items)}</ul>'



def _render_build_card(pokemon_name: str, build: PokemonBuild | None) -> None:
    profile = _pokemon_profile(pokemon_name)
    image = profile["image"]
    art = f'<img src="{escape(image, quote=True)}" alt="">' if image else "画像未登録"
    details = "<p>型は未設定</p>"
    if build is not None:
        item = build.get("item") or "未設定"
        icon = item_icon_data_url(item)
        image = f'<img src="{icon}" width="28" height="28" alt="">' if icon else ""
        nature = escape(build.get("nature") or "未設定")
        ability = entity_tip("abilities", build.get("ability") or "未設定")
        fields = f"<div><dt>性格</dt><dd>{nature}</dd></div><div><dt>特性</dt><dd>{ability}</dd></div>"
        fields += f'<div><dt>持ち物</dt><dd class="chat-build-item">{image}<span>{entity_tip("items", item)}</span></dd></div>'
        details = f'<dl class="chat-build-fields">{fields}</dl>'
    moves = _build_moves(build.get("moves", []) if build is not None else [])
    st.markdown(
        '<div class="chat-build-card">'
        f'<div class="chat-build-art">{art}</div>'
        f'<div class="chat-build-title"><h2>{pokemon_tip(pokemon_name, profile)}</h2>'
        f'<div class="chat-build-types">{type_badges(profile["type"])}</div></div>'
        f'<div class="chat-build-techniques">{moves}</div>'
        '<div class="chat-build-stats">'
        f'{details}<div role="group" aria-label="実数値（Lv.50）">'
        f'{_stat_meters(pokemon_name, build or {})}</div></div></div>',
        unsafe_allow_html=True,
    )


def _select_build_card(user_id: str, conversation_id: str | None, index: int) -> None:
    st.session_state["chat_build_card_indexes"][(user_id, conversation_id)] = index


@st.fragment
def _render_build_carousel(
    user_id: str, conversation_id: str | None, pokemon_names: list[str], builds: PokemonBuildMap
) -> None:
    indexes = st.session_state.setdefault("chat_build_card_indexes", {})
    last = len(pokemon_names) - 1
    index = max(0, min(indexes.get((user_id, conversation_id), 0), last))
    name = pokemon_names[index]
    with st.container(key="chat_build_carousel"):
        _render_build_card(name, builds.get(name))
        mount_chat_card_panel()
        if last == 0:
            return
        st.button(
            "", icon=":material/chevron_left:", help="前のポケモン",
            key="previous_build_card", disabled=index == 0,
            on_click=_select_build_card, args=(user_id, conversation_id, index - 1),
        )
        st.button(
            "", icon=":material/chevron_right:", help="次のポケモン",
            key="next_build_card", disabled=index == last,
            on_click=_select_build_card, args=(user_id, conversation_id, index + 1),
        )



@dataclass
class QuestionDraft:
    id: str
    content: str
    conversation_id: str
    creation_attempted: bool = False
    error: str | None = None


def _queue_question(user_id: str, conversation_id: str | None) -> None:
    prompt = (st.session_state.get("chat_prompt") or "").strip()
    if prompt:
        st.session_state.get("chat_openings", {}).pop((user_id, conversation_id), None)
        drafts = st.session_state.setdefault("chat_question_drafts", {})
        drafts.setdefault(
            (user_id, conversation_id),
            QuestionDraft(str(uuid4()), prompt, conversation_id or str(uuid4())),
        )


def _retry_question(draft: QuestionDraft) -> None:
    draft.error = None


def _render_question_retry(draft: QuestionDraft) -> None:
    st.button("保存を再試行する", key="retry_save_question", on_click=_retry_question, args=(draft,))


def _retry_reply(conversation_id: str, question_id: str) -> None:
    st.session_state.chat_reply_request = (conversation_id, question_id)


def _retry_opening(user_id: str, conversation_id: str) -> None:
    st.session_state["chat_openings"][(user_id, conversation_id)] = "retry"


def _reply_pokemon(names: list[str], builds: PokemonBuildMap) -> list[ReplyPokemon]:
    pokemon: list[ReplyPokemon] = []
    unset = {"", "指定なし", "指定しない", "未設定", "特性データを取得できません"}
    for name in names:
        build = builds.get(name, {})
        info: ReplyPokemon = {"name": name}
        if showdown_id := SHOWDOWN_IDS.get(name):
            info["showdown_id"] = showdown_id
        if moves := [move for move in build.get("moves", []) if move not in unset]:
            info["moves"] = moves
            move_ids = {move: move_id for move in moves if (move_id := move_showdown_id(move))}
            if move_ids:
                info["move_ids"] = move_ids
        if (nature := build.get("nature", "")) not in unset:
            info["nature"] = nature
        if (ability := build.get("ability", "")) not in unset:
            info["ability"] = ability
            if ability_id := ABILITY_SHOWDOWN_IDS.get(ability):
                info["ability_id"] = ability_id
        if (item := build.get("item", "")) not in unset:
            info["item"] = item
            if item_id := ITEM_SHOWDOWN_IDS.get(item):
                info["item_id"] = item_id
        if "stat_points" in build:
            info["stat_points"] = dict(build["stat_points"])
        if stats := build.get("actual_stats"):
            info["actual_stats"] = dict(stats)
        pokemon.append(info)
    return pokemon


def _render_reply(
    store: ConversationStore,
    conversation_id: str,
    question_id: str | None,
    pokemon: list[ReplyPokemon],
) -> None:
    saved_answer = None
    analyses = []

    def chunks():
        nonlocal saved_answer
        saved_answer = yield from stream_reply(
            store, conversation_id, question_id, pokemon=pokemon,
            on_analysis=analyses.append, on_progress=status.caption,
        )

    reply = st.empty()
    try:
        with reply.container(), st.chat_message("assistant"):
            status = st.empty()
            text = st.empty()
            with text.container(), st.spinner("回答を考えています…"), closing(chunks()) as stream:
                displayed = st.write_stream(stream)
            status.empty()
            text.html(analysis_html(analyses[0] if analyses else None, saved_answer or displayed))
    except (ChatError, ConversationError):
        reply.empty()
        raise


def _show_question(slot, draft: QuestionDraft):
    with slot.container(), st.chat_message("user"):
        st.write(draft.content)
        status = st.empty()
        if draft.error:
            status.error(draft.error)
        else:
            status.caption("保存中…")
        return status


def _save_question(
    store: ConversationStore, conversation_id: str | None, draft: QuestionDraft, drafts: dict,
) -> dict:
    if conversation_id is None:
        conversation_id = draft.conversation_id
        # A retry can recover a conversation whose insert committed before the response was lost.
        existing = store.get(conversation_id) if draft.creation_attempted else None
        if existing is None:
            draft.creation_attempted = True
            store.create(conversation_id=conversation_id)
        drafts[(store.user_id, conversation_id)] = drafts.pop((store.user_id, None))
        st.query_params["conversation_id"] = conversation_id
        st.session_state.active_conversation_id = conversation_id
    return store.save_question(conversation_id, draft.id, draft.content)


def render() -> None:
    configure_page("推しポケラボ | 相談", "pokemon.css")
    raw_id = st.query_params.get("conversation_id")
    conversation_id = conversation_id_from_url(raw_id)
    cards = st.empty()
    history = st.container()
    pending = st.empty()
    controls = st.container()

    drafts = st.session_state.get("chat_question_drafts", {})
    account = st.session_state.get("current_account")
    draft = None
    if account and st.session_state.get("auth_client") is not None:
        draft = drafts.get((str(account.id), conversation_id))
    # Only this session's own draft is shown before checking the account and reading stored messages.
    draft_status = _show_question(pending, draft) if draft else None

    store = require_conversation_store()
    mount_tooltips()
    verified_draft = drafts.get((store.user_id, conversation_id))
    if draft is not verified_draft:
        pending.empty()
        draft = verified_draft
        draft_status = _show_question(pending, draft) if draft else None

    try:
        saved = store.find_with_messages(conversation_id) if conversation_id else None
        conversation, messages = saved or ({}, None if conversation_id else [])
    except ConversationError as error:
        if draft is None:
            raise
        draft.error = str(error)
        draft_status.error(draft.error)
        with controls:
            _render_question_retry(draft)
        return
    if raw_id and (conversation_id is None or messages is None):
        pending.empty()
        st.warning("この会話は開けません。履歴から選ぶか、新しい相談を始めてください。")
        render_sidebar(store)
        return

    title = conversation.get("title") or "新しいチャット"
    st.html(
        f'<div class="chat-thread-title" role="heading" aria-level="1" '
        f'title="{escape(title, quote=True)}">{escape(title)}</div>'
    )

    openings = st.session_state.setdefault("chat_openings", {})
    opening_key = (store.user_id, conversation_id)
    if messages or draft:
        openings.pop(opening_key, None)
    opening_status = openings.get(opening_key)
    start_opening = opening_status == "retry" or (
        opening_status == "queued" and st.query_params.get("opening") == "1"
    )
    if start_opening:
        # Keep an explicit retry available if the page reruns before the save.
        openings[opening_key] = "failed"
    st.query_params.pop("opening", None)

    pokemon_context = conversation.get("pokemon_context") or {}
    pokemon_names = pokemon_context.get("names", [])
    builds = pokemon_context.get("builds", {})
    reply_pokemon = _reply_pokemon(pokemon_names, builds)
    if pokemon_names:
        with cards.container():
            _render_build_carousel(store.user_id, conversation_id, pokemon_names, builds)
            st.space(15)
    with history:
        if messages or draft or start_opening:
            for message in messages:
                with st.chat_message(message["role"]):
                    if message["role"] == "assistant":
                        st.html(analysis_html(message.get("analysis_data"), message["content"]))
                    else:
                        st.write(message["content"])
        else:
            st.markdown(
                '<div class="chat-empty-note">相談したいことを入力してください。過去の発言がある場合は、この下に表示されます。</div>',
                unsafe_allow_html=True,
            )

    awaiting_reply = bool(messages and messages[-1]["role"] == "user")
    question_id = str(messages[-1]["id"]) if awaiting_reply else None
    reply_request = st.session_state.pop("chat_reply_request", None)
    start_reply = reply_request == (conversation_id, question_id)
    if draft and any(str(message["id"]) == draft.id for message in messages):
        pending.empty()
        drafts.pop((store.user_id, conversation_id))
        start_reply = start_reply or (question_id == draft.id and draft.error is None)
        draft = None
    elif draft and draft.error is None:
        try:
            question = _save_question(store, conversation_id, draft, drafts)
        except ConversationError as error:
            conversation_id = conversation_id_from_url(st.query_params.get("conversation_id"))
            draft.error = str(error)
            draft_status.error(draft.error)
        else:
            conversation_id = draft.conversation_id
            drafts.pop((store.user_id, conversation_id))
            draft_status.empty()
            draft = None
            question_id = str(question["id"])
            awaiting_reply = start_reply = True
            st.session_state.pop(f"conversation_history:{store.user_id}", None)

    with controls:
        if conversation_id and start_opening:
            try:
                _render_reply(store, conversation_id, None, reply_pokemon)
            except (ChatError, ConversationError) as error:
                st.error(str(error))
            else:
                openings.pop(opening_key, None)
                st.session_state.pop(f"conversation_history:{store.user_id}", None)
        if conversation_id and openings.get(opening_key) == "failed":
            st.button(
                "最初のメッセージを再試行する",
                key="retry_chat_opening",
                on_click=_retry_opening,
                args=(store.user_id, conversation_id),
            )
        if awaiting_reply and start_reply:
            try:
                _render_reply(store, conversation_id, question_id, reply_pokemon)
            except (ChatError, ConversationError) as error:
                st.error(str(error))
            else:
                awaiting_reply = False
                st.session_state.pop(f"conversation_history:{store.user_id}", None)
        if awaiting_reply:
            st.button(
                "回答を再試行する", key="retry_chat_reply",
                on_click=_retry_reply, args=(conversation_id, question_id),
            )
        if draft:
            _render_question_retry(draft)

    st.chat_input(
        "相棒のこと、気になることを聞いてみよう",
        key="chat_prompt",
        disabled=awaiting_reply or draft is not None,
        on_submit=_queue_question,
        args=(store.user_id, conversation_id),
    )
    render_sidebar(store)


render()
