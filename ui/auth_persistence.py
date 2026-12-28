"""Keep Supabase auth tokens in the current browser tab across reloads."""

import json
from uuid import uuid4

import streamlit as st

from back.auth import Client, create_auth_client, get_account_session


COMMAND_KEY = "_auth_session_command"
STORED_SESSION_KEY = "_auth_session_value"

_AUTH_SESSION_JS = """
export default function ({ data, setStateValue }) {
  const storageKey = "pkczk_auth_session_v1";
  const action = data?.action || "sync";
  const requestId = data?.request_id || "";

  let storageError = null;
  try {
    const cleanupKey = "pkczk_old_auth_cookies_removed_v1";
    if (sessionStorage.getItem(cleanupKey) !== "1") {
      for (const cookieName of ["pkczk_auth_session", "pkczk_auth_session_v2"]) {
        document.cookie = `${cookieName}=; Max-Age=0; Path=/; SameSite=Strict`;
      }
      sessionStorage.setItem(cleanupKey, "1");
    }
  } catch (_) {}

  let ack = null;
  const readSession = () => {
    try { return sessionStorage.getItem(storageKey); }
    catch (_) { storageError = "ブラウザーのタブ保存機能を利用できません。"; return null; }
  };
  const writeSession = (value) => {
    try { sessionStorage.setItem(storageKey, value); return true; }
    catch (_) { storageError = "ブラウザーのタブ保存機能を利用できません。"; return false; }
  };
  const removeSession = () => {
    try { sessionStorage.removeItem(storageKey); return true; }
    catch (_) { storageError = "ブラウザーのタブ保存機能を利用できません。"; return false; }
  };

  let session = readSession();
  if (action === "write" && requestId) {
    session = data.session;
    if (typeof session === "string" && session) {
      if (!writeSession(session)) session = null;
    } else {
      removeSession();
      session = null;
    }
    ack = requestId;
  } else if (action === "clear" && requestId) {
    removeSession();
    session = null;
    ack = requestId;
  }

  setStateValue("snapshot", {
    ready: true,
    session,
    storage_error: storageError,
    ack,
  });

  let hiddenTimer = null;
  const onVisibilityChange = () => {
    if (document.visibilityState === "hidden") {
      window.clearTimeout(hiddenTimer);
      hiddenTimer = window.setTimeout(() => {
        if (document.visibilityState !== "hidden") return;
        removeSession();
        setStateValue("snapshot", {
          ready: true,
          session: null,
          storage_error: storageError,
          ack: null,
        });
      }, 1000);
      return;
    }
    window.clearTimeout(hiddenTimer);
    hiddenTimer = null;
  };

  document.addEventListener("visibilitychange", onVisibilityChange);
  return () => {
    window.clearTimeout(hiddenTimer);
    document.removeEventListener("visibilitychange", onVisibilityChange);
  };
}
"""


def _on_bridge_state_change() -> None:
    """Let Streamlit rerun after browser-side session state changes."""


@st.cache_resource(show_spinner=False)
def _auth_session_component():
    return st.components.v2.component(
        "pkczk_auth_session_bridge",
        html="<span hidden></span>",
        js=_AUTH_SESSION_JS,
    )


class AuthSessionBridge:
    def __init__(self, result) -> None:
        snapshot = result.get("snapshot")
        if not isinstance(snapshot, dict):
            snapshot = {}
        self.result = snapshot
        self.ready = bool(snapshot.get("ready", False))
        self.session = snapshot.get("session")
        self.ack = snapshot.get("ack")
        self.storage_error = snapshot.get("storage_error")
        self.pending = isinstance(st.session_state.get(COMMAND_KEY), dict)


def auth_session_bridge() -> AuthSessionBridge:
    command = st.session_state.get(COMMAND_KEY)
    if not isinstance(command, dict):
        command = {"action": "sync", "request_id": "sync"}
    result = _auth_session_component()(
        key="pkczk_auth_session_bridge",
        data=command,
        default={
            "snapshot": {
                "ready": False,
                "session": None,
                "ack": None,
                "storage_error": None,
            }
        },
        on_snapshot_change=_on_bridge_state_change,
    )

    pending = st.session_state.get(COMMAND_KEY)
    snapshot = result.get("snapshot")
    if not isinstance(snapshot, dict):
        snapshot = {}
    if isinstance(pending, dict) and snapshot.get("ack") == pending.get("request_id"):
        st.session_state[STORED_SESSION_KEY] = snapshot.get("session")
        st.session_state.pop(COMMAND_KEY, None)
    elif snapshot.get("ready") and not isinstance(pending, dict):
        st.session_state[STORED_SESSION_KEY] = snapshot.get("session")

    return AuthSessionBridge(result)


def _queue_session_command(action: str, session: str | None = None) -> None:
    st.session_state[COMMAND_KEY] = {
        "action": action,
        "request_id": uuid4().hex,
        "session": session,
    }


def auth_session_pending() -> bool:
    return isinstance(st.session_state.get(COMMAND_KEY), dict)


def _new_client_from_session(raw_session: str) -> Client | None:
    try:
        saved = json.loads(raw_session)
        access_token = saved["access_token"]
        refresh_token = saved["refresh_token"]
        if not isinstance(access_token, str) or not isinstance(refresh_token, str):
            return None
        client = create_auth_client()
        client.auth.set_session(access_token, refresh_token)
        return client
    except Exception:
        # Never expose tokens or SDK details in the UI.
        return None


def restore_auth_client(bridge: AuthSessionBridge) -> Client | None:
    """Restore an authenticated Supabase client from this tab's sessionStorage."""
    if not bridge.ready:
        return None
    if isinstance(st.session_state.get(COMMAND_KEY), dict):
        return st.session_state.get("auth_client")

    raw_session = bridge.session
    if not isinstance(raw_session, str) or not raw_session:
        st.session_state.pop("auth_client", None)
        st.session_state.pop("current_account", None)
        return create_auth_client()

    existing = st.session_state.get("auth_client")
    if existing is not None:
        try:
            current = get_account_session(existing)
            if (
                current is not None
                and current.access_token
                and current.refresh_token
                and json.loads(raw_session).get("access_token") == current.access_token
                and json.loads(raw_session).get("refresh_token") == current.refresh_token
            ):
                return existing
        except Exception:
            pass

    client = _new_client_from_session(raw_session)
    if client is None:
        st.session_state.pop("auth_client", None)
        _queue_session_command("clear")
        return create_auth_client()
    st.session_state.auth_client = client
    return client


def persist_auth_session(client: Client) -> bool:
    """Queue a tab-local session write; return True when a rerun must wait for it."""
    session = get_account_session(client)
    if session is None:
        clear_persisted_auth_session()
        return True

    value = json.dumps({
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
    })
    if (
        value == st.session_state.get(STORED_SESSION_KEY)
        and not isinstance(st.session_state.get(COMMAND_KEY), dict)
    ):
        return False
    _queue_session_command("write", value)
    return True


def clear_persisted_auth_session() -> None:
    """Queue removal from this tab's browser storage."""
    _queue_session_command("clear")
