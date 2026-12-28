"""Account-owned presets for Pokémon builds."""

from datetime import datetime, timezone

from httpx import HTTPError
from postgrest.exceptions import APIError
import streamlit as st
from supabase import Client


class BuildPresetError(RuntimeError):
    """A preset operation failed with a safe message for the UI."""


def _fetch(query) -> list[dict]:
    try:
        return query.execute().data or []
    except (APIError, HTTPError, OSError):
        raise BuildPresetError(
            "型プリセットを読み込めませんでした。時間をおいて再度お試しください。"
        ) from None


@st.cache_data(ttl=20, show_spinner=False)
def _list_build_presets_cached(
    user_id: str, pokemon_name: str, _client: Client
) -> list[dict]:
    rows = _fetch(
        _client.table("pokemon_build_presets")
        .select("id, name, pokemon_name, build, updated_at")
        .eq("user_id", user_id)
        .order("name")
    )
    return [
        row for row in rows
        if isinstance(row, dict)
        and isinstance(row.get("build"), dict)
        and pokemon_name in preset_pokemon_names(row)
    ]


@st.cache_data(ttl=20, show_spinner=False)
def _list_all_build_presets_cached(user_id: str, _client: Client) -> list[dict]:
    rows = _fetch(
        _client.table("pokemon_build_presets")
        .select("id, name, pokemon_name, build, updated_at")
        .eq("user_id", user_id)
        .order("pokemon_name")
        .order("name")
    )
    return [
        row for row in rows
        if isinstance(row, dict) and isinstance(row.get("build"), dict)
    ]


def _clear_build_preset_caches() -> None:
    _list_build_presets_cached.clear()
    _list_all_build_presets_cached.clear()


def list_build_presets(client: Client, user_id: str, pokemon_name: str) -> list[dict]:
    return _list_build_presets_cached(user_id, pokemon_name, client)


def list_all_build_presets(client: Client, user_id: str) -> list[dict]:
    return _list_all_build_presets_cached(user_id, client)


def preset_pokemon_names(preset: dict) -> list[str]:
    """Return every Pokémon represented by a preset, including legacy presets."""
    build = preset.get("build")
    if isinstance(build, dict):
        names = build.get("pokemon_names")
        if isinstance(names, list):
            return [name for name in names if isinstance(name, str)]
    name = preset.get("pokemon_name")
    return [name] if isinstance(name, str) else []


def preset_build_for_pokemon(preset: dict, pokemon_name: str) -> dict | None:
    """Read a Pokémon build from a team preset or a legacy single build preset."""
    build = preset.get("build")
    if not isinstance(build, dict):
        return None
    team_builds = build.get("pokemon_builds")
    if isinstance(team_builds, dict):
        selected = team_builds.get(pokemon_name)
        return selected if isinstance(selected, dict) else None
    if preset.get("pokemon_name") == pokemon_name:
        return build
    return None


def make_team_preset_build(pokemon_names: list[str], builds: dict[str, dict]) -> dict:
    return {
        "preset_version": 2,
        "pokemon_names": pokemon_names,
        "pokemon_builds": {name: builds[name] for name in pokemon_names if name in builds},
    }


def save_build_preset(
    client: Client,
    user_id: str,
    pokemon_name: str,
    name: str,
    build: dict,
    *,
    preset_id: str | None = None,
) -> dict:
    name = name.strip()
    if not name or len(name) > 50:
        raise BuildPresetError("プリセット名は1〜50文字で入力してください。")
    if not isinstance(build, dict):
        raise BuildPresetError("型の内容を保存できませんでした。")

    values = {
        "user_id": user_id,
        "pokemon_name": pokemon_name,
        "name": name,
        "build": build,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    query = client.table("pokemon_build_presets")
    try:
        if preset_id:
            request = query.update(values).eq("id", preset_id).eq("user_id", user_id)
        else:
            request = query.insert(values)
        response = request.select("id, name, pokemon_name, build, updated_at").execute()
    except (APIError, HTTPError, OSError):
        raise BuildPresetError(
            "型プリセットを保存できませんでした。時間をおいて再度お試しください。"
        ) from None
    rows = response.data or []
    if not rows:
        raise BuildPresetError("型プリセットを保存できませんでした。再度お試しください。")
    _clear_build_preset_caches()
    return rows[0]


def delete_build_preset(client: Client, user_id: str, preset_id: str) -> None:
    try:
        client.table("pokemon_build_presets").delete().eq("id", preset_id).eq(
            "user_id", user_id
        ).execute()
    except (APIError, HTTPError, OSError):
        raise BuildPresetError(
            "型プリセットを削除できませんでした。時間をおいて再度お試しください。"
        ) from None
    _clear_build_preset_caches()
