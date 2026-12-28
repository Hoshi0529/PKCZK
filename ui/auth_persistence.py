"""Persist Supabase auth tokens in the current browser across page reloads."""

import json
from urllib.parse import unquote

import streamlit as st
from streamlit_cookies_controller import CookieController

from back.auth import AuthenticationError, Client, create_auth_client, get_account_session


AUTH_COOKIE = "pkczk_auth_session"
AUTH_COOKIE_MAX_AGE = 60 * 60 * 24 * 30


def cookie_controller() -> CookieController:
    # Do not cache this object: each Streamlit browser session needs its own component.
    controller = CookieController(key="pkczk_cookie_controller")
    _ensure_cookie_map(controller)
    return controller


def _ensure_cookie_map(controller: CookieController) -> dict:
    """Normalize the component's initial None result to an empty cookie map."""
    cookies = controller.getAll()
    if not isinstance(cookies, dict):
        cookies = {}
        # CookieController 0.0.3 may receive None before its frontend initializes.
        controller._CookieController__cookies = cookies
    return cookies


def _get_cookie(controller: CookieController, name: str):
    return _ensure_cookie_map(controller).get(name)


def _remove_cookie_if_loaded(controller: CookieController) -> None:
    # CookieController.remove() raises if its in-memory cookie map is stale.
    if _get_cookie(controller, AUTH_COOKIE) is not None:
        controller.remove(AUTH_COOKIE)


def restore_auth_client(controller: CookieController) -> Client | None:
    """Create the auth client and restore its session from this browser's cookie."""
    client = st.session_state.get("auth_client")
    if client is not None:
        return client

    client = create_auth_client()
    # The component can be one rerun behind immediately after a full browser reload.
    # Streamlit's request context already contains cookies sent on the websocket handshake.
    raw_session = _get_cookie(controller, AUTH_COOKIE) or st.context.cookies.get(AUTH_COOKIE)
    if not raw_session:
        return client
    if isinstance(raw_session, str) and raw_session.startswith("%"):
        raw_session = unquote(raw_session)

    try:
        saved = json.loads(raw_session)
        access_token = saved["access_token"]
        refresh_token = saved["refresh_token"]
        if not isinstance(access_token, str) or not isinstance(refresh_token, str):
            raise ValueError
        client.auth.set_session(access_token, refresh_token)
    except (KeyError, TypeError, ValueError):
        _remove_cookie_if_loaded(controller)
        return client
    except Exception:
        # Never expose token or SDK error details in the UI.
        _remove_cookie_if_loaded(controller)
        return client

    st.session_state.auth_client = client
    return client


def persist_auth_session(controller: CookieController, client: Client) -> None:
    session = get_account_session(client)
    if session is None:
        _remove_cookie_if_loaded(controller)
        return
    value = json.dumps({
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
    })
    _ensure_cookie_map(controller)
    controller.set(
        AUTH_COOKIE,
        value,
        max_age=AUTH_COOKIE_MAX_AGE,
        path="/",
        # Local Streamlit commonly runs on plain HTTP; Secure cookies are then rejected.
        secure=st.context.url.startswith("https://"),
        same_site="strict",
    )


def clear_persisted_auth_session(controller: CookieController) -> None:
    _remove_cookie_if_loaded(controller)
