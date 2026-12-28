"""Bind conversation access to the authenticated Streamlit session."""

from collections.abc import Iterable

import streamlit as st

from back.auth import AuthenticationError, get_verified_account
from back.conversations import ConversationStore
from ui.auth_persistence import (
    auth_session_bridge,
    auth_session_pending,
    persist_auth_session,
    restore_auth_client,
)
from ui.pokemon_types import PokemonBuildMap


def require_conversation_store() -> ConversationStore:
    try:
        bridge = auth_session_bridge()
        client = restore_auth_client(bridge)
    except AuthenticationError as error:
        st.error(str(error))
        st.stop()
    if bridge.storage_error:
        st.error(bridge.storage_error)
        st.stop()
    if not bridge.ready or auth_session_pending():
        st.stop()
    try:
        user = get_verified_account(client) if client is not None else None
    except AuthenticationError as error:
        st.error(str(error))
        st.stop()
    if user is None:
        # Give the browser-side tab storage bridge one rerun to finish loading
        # before routing an unauthenticated visitor to the login page.
        if not st.session_state.get("auth_restore_retry_used", False):
            st.session_state.auth_restore_retry_used = True
            st.rerun()
        st.session_state.pop("auth_client", None)
        st.session_state.pop("current_account", None)
        st.session_state.pop("auth_restore_retry_used", None)
        st.session_state.pop("chat_reply_request", None)
        st.session_state.pop("chat_question_drafts", None)
        st.session_state.pop("chat_openings", None)
        st.switch_page("app_pages/login.py")
    st.session_state.pop("auth_restore_retry_used", None)
    try:
        if persist_auth_session(client):
            st.stop()
    except AuthenticationError as error:
        st.error(str(error))
        st.stop()
    st.session_state.current_account = user
    return ConversationStore(client, str(user.id))


def open_conversation(conversation_id: str, *, opening_for: str | None = None) -> None:
    st.session_state.active_conversation_id = conversation_id
    params = {"conversation_id": conversation_id}
    if opening_for is not None:
        st.session_state.setdefault("chat_openings", {})[(opening_for, conversation_id)] = "queued"
        params["opening"] = "1"
    st.switch_page("app_pages/chat.py", query_params=params)


def create_pokemon_conversation(
    store: ConversationStore, pokemon_names: Iterable[str], *,
    builds: PokemonBuildMap | None = None,
) -> dict:
    names = [name for name in pokemon_names if name]
    conversation = store.create(
        f"{'、'.join(names)}の相談",
        pokemon_context={"names": names, "builds": builds or {}},
    )
    st.session_state.pop(f"conversation_history:{store.user_id}", None)
    return conversation
