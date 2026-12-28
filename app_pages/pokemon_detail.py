import json
import re
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import cast

import streamlit as st

from back.champions_battle_data import BattleDataResponse, BattleRow, rows_for_category
from back.build_presets import (
    BuildPresetError,
    delete_build_preset,
    list_build_presets,
    make_team_preset_build,
    preset_build_for_pokemon,
    preset_pokemon_names,
    save_build_preset,
)
from back.conversations import ConversationError, ConversationStore
from back.pokemon_metadata import fetch_species_metadata
from ui.chat_session import (
    create_pokemon_conversation,
    open_conversation,
    require_conversation_store,
)
from ui.battle_data import API_ATTRIBUTION
from ui.item_picker import image_selectbox
from ui.pokemon_catalog import POKEMON, pokemon_image_url
from ui.pokemon_identity_cards import pokemon_identity_cards
from ui.item_icons import item_icon_data_url
from ui.move_display import move_display
from ui.tooltips import mount_tooltips
from ui.layout import configure_page
from ui.sidebar import render_sidebar
from ui.pokemon_stats import NATURE_MODIFIERS, calculate_champions_stats, metadata_stats
from ui.pokemon_types import (
    MAX_TOTAL_STAT_POINTS,
    STAT_NAMES,
    PokemonBuild,
    PokemonBuildMap,
    PokemonProfile,
    StatName,
    StatPointValues,
    stat_point_slider_max,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _read_json(filename: str) -> dict:
    try:
        with (DATA_DIR / filename).open(encoding="utf-8") as file:
            result = json.load(file)
        return result if isinstance(result, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


POKEMON_NAMES = _read_json("pokemon_champions_names_all_forms.json")
PCBD_FORMS = _read_json("pcbd_forms.json")
POKEMON_MOVES = _read_json("pokemon_moves.json")
MOVE_NAMES = _read_json("move_names_ja_en.json")
ABILITY_NAMES_JA = _read_json("pcbd_ability_names_ja.json")
ITEM_SHOWDOWN_IDS = _read_json("item_showdown_ids.json")
FORM_ABILITY_OVERRIDES = {
    "tatsugirimega": ["Special Order"],
    "tatsugiridroopymega": ["Special Order"],
    "tatsugiristretchymega": ["Special Order"],
}
ITEM_ICON_DIR = Path(__file__).resolve().parents[1] / "ui" / "assets" / "items"
MOVE_CATEGORY_ICON_DIR = DATA_DIR / "move_category_icons"
PLACEHOLDER = "\u9078\u629e\u3057\u3066\u304f\u3060\u3055\u3044"
POKEMON_ID_BY_NAME = {
    names.get("name_ja"): pokemon_id
    for pokemon_id, names in POKEMON_NAMES.items()
    if isinstance(names, dict)
    and isinstance(names.get("name_ja"), str)
    and isinstance(PCBD_FORMS.get(pokemon_id), dict)
    and PCBD_FORMS[pokemon_id].get("metadata_row_available")
}


def _category_rows(
    battle_data: BattleDataResponse | None, category: str
) -> list[BattleRow]:
    return rows_for_category(battle_data, category) if battle_data else []


def _options_from_api(rows: list[BattleRow]) -> list[str]:
    return list(dict.fromkeys(row["name"] for row in rows if row.get("name")))


@st.cache_data(show_spinner=False)
def _load_local_options(filename: str, key: str) -> list[str]:
    try:
        with (DATA_DIR / filename).open(encoding="utf-8") as file:
            return cast(list[str], json.load(file)[key])
    except (OSError, KeyError, json.JSONDecodeError, TypeError):
        return []


def _showdown_id_for_name(pokemon_name: str) -> str | None:
    return POKEMON_ID_BY_NAME.get(pokemon_name)


def _mega_stone_for_pokemon(pokemon_name: str) -> str | None:
    """選択中のメガフォームに対応するメガストーンを持ち物一覧から探す。"""
    showdown_id = _showdown_id_for_name(pokemon_name)
    if not _is_mega_pokemon(pokemon_name) or not showdown_id:
        return None
    form_names = POKEMON_NAMES.get(showdown_id)
    japanese = form_names.get("name_ja") if isinstance(form_names, dict) else None
    mega_prefix = "\u30e1\u30ac"
    if not isinstance(japanese, str) or not japanese.startswith(mega_prefix):
        return None

    # 「メガ」を外し、X/Y/Zの違いを保ったまま候補の石名を組み立てる。
    root = japanese[len(mega_prefix):]
    # Tatsugiri's Mega forms include their body shape in parentheses, but all
    # three forms use the same Tatsugirinite.
    root = re.split(r"[（(]", root, maxsplit=1)[0]
    variant = ""
    if root[-1:] in ("X", "Y", "Z", "\uff38", "\uff39", "\uff3a"):
        variant = {
            "X": "X",
            "Y": "Y",
            "Z": "Z",
            "\uff38": "X",
            "\uff39": "Y",
            "\uff3a": "Z",
        }[root[-1]]
        root = root[:-1]

    night = "\u30ca\u30a4\u30c8"
    candidates = [root + night + variant]
    # 石の名前には語尾の長音や仮名を省くものがあるため、表記候補を追加する。
    if root.endswith("\u30ca"):
        candidates.append(root + "\u30a4\u30c8" + variant)
    if root.endswith("\u30fc"):
        candidates.append(root[:-1] + night + variant)
    if root.endswith("\u30f3"):
        candidates.append(root[:-1] + night + variant)
    if variant:
        candidates.append(root + variant + night)
    candidates.append(root[:-1] + night + variant)

    available_items = _load_local_options("items.json", "items")
    return next((stone for stone in candidates if stone in available_items), None)


def _is_mega_pokemon(pokemon_name: str) -> bool:
    """通常のポケモン名と区別して、メガフォームかどうかを判定する。"""
    showdown_id = _showdown_id_for_name(pokemon_name)
    if not showdown_id or "mega" not in showdown_id:
        return False
    form_names = POKEMON_NAMES.get(showdown_id)
    japanese = form_names.get("name_ja") if isinstance(form_names, dict) else None
    form = PCBD_FORMS.get(showdown_id)
    saved_name = form.get("saved_name") if isinstance(form, dict) else None
    return (
        isinstance(japanese, str)
        and japanese.startswith("\u30e1\u30ac")
        and isinstance(saved_name, str)
        and saved_name.startswith("Mega ")
    )


UNSPECIFIED_ITEM = "\u6307\u5b9a\u3057\u306a\u3044"


@lru_cache(maxsize=1)
def _mega_stone_names() -> frozenset[str]:
    return frozenset(
        stone
        for name in POKEMON_ID_BY_NAME
        if _is_mega_pokemon(name)
        if (stone := _mega_stone_for_pokemon(name))
    )


def _other_roster_item(
    current_name: str,
    roster: list[tuple[str, str, PokemonProfile]],
    builds: PokemonBuildMap,
) -> str | None:
    for _, name, _ in roster:
        if name == current_name:
            continue
        item_key = _key(name, "item")
        saved_build = builds.get(name, {})
        item = st.session_state.get(item_key, saved_build.get("item"))
        if isinstance(item, str) and item != UNSPECIFIED_ITEM:
            return item
    return None


def _deduplicate_build_items(
    names: list[str], builds: PokemonBuildMap
) -> None:
    """Keep the first specified item and clear later duplicate or invalid Mega items."""
    mega_stone_names = _mega_stone_names()
    seen_items: set[str] = set()
    for name in names:
        build = builds.get(name)
        if not isinstance(build, dict):
            continue
        item = build.get("item")
        if not isinstance(item, str) or item == UNSPECIFIED_ITEM:
            continue
        invalid_mega_item = item in mega_stone_names and not _is_mega_pokemon(name)
        if invalid_mega_item or item in seen_items:
            build["item"] = UNSPECIFIED_ITEM
            item_key = _key(name, "item")
            st.session_state[item_key] = UNSPECIFIED_ITEM
            continue
        seen_items.add(item)


@st.cache_data(ttl=24 * 60 * 60, show_spinner=False)
def _fetch_species_metadata(pokemon_name: str) -> dict[str, object] | None:
    showdown_id = _showdown_id_for_name(pokemon_name)
    return fetch_species_metadata(showdown_id) if showdown_id else None


def _metadata_abilities(
    pokemon_name: str,
    metadata: dict[str, object] | None,
    fallback: list[str],
) -> list[str]:
    showdown_id = _showdown_id_for_name(pokemon_name)
    override = FORM_ABILITY_OVERRIDES.get(showdown_id or "")
    if override:
        return [ABILITY_NAMES_JA.get(name, name) for name in override]

    raw = metadata.get("abilities") if metadata else None
    if isinstance(raw, str) and raw:
        return [
            ABILITY_NAMES_JA.get(name.strip(), name.strip())
            for name in raw.split("|")
            if name.strip()
        ]
    return fallback


def _local_moves(pokemon_name: str, fallback: list[str]) -> list[str]:
    showdown_id = _showdown_id_for_name(pokemon_name)
    moves = POKEMON_MOVES.get(showdown_id, []) if showdown_id else []
    if not isinstance(moves, list) or not moves:
        return fallback
    localized: list[str] = []
    for move_id in moves:
        move_info = MOVE_NAMES.get(move_id)
        if isinstance(move_info, dict):
            name = move_info.get("name_ja") or move_info.get("name_en")
        else:
            name = None
        if isinstance(name, str) and name and name not in localized:
            localized.append(name)
    return localized or fallback


def _move_picker_metadata(move_names: list[str]) -> tuple[
    dict[str, str], dict[str, str], dict[str, dict[str, str]], dict[str, list[str] | None]
]:
    images = {}
    details = {}
    categories = {}
    tags = {}
    for name in move_names:
        move = move_display(name)
        if move.type_icon:
            images[name] = move.type_icon
        details[name] = "　".join(move.details)
        if move.category_icon:
            categories[name] = {"label": move.category, "image": move.category_icon}
        tags[name] = move.tags
    return images, details, categories, tags


def _format_options(rows: list[BattleRow]):
    usage = {
        row["name"]: row.get("percentage", "")
        for row in rows
        if row.get("name")
    }
    return lambda name: (
        f"{_localized_move_name(name)}?{usage[name]}"
        if usage.get(name)
        else _localized_move_name(name)
    )


def _localized_move_name(name: str) -> str:
    """Translate API move names when a local translation is available."""
    for move_info in MOVE_NAMES.values():
        if isinstance(move_info, dict) and move_info.get("name_en") == name:
            localized = move_info.get("name_ja")
            return localized if isinstance(localized, str) and localized else name
    return name


def _load_stat_points(saved: PokemonBuild) -> StatPointValues:
    if "stat_points" in saved:
        points = saved.get("stat_points", {})
        return {
            stat: min(32, max(0, int(points.get(stat, 0))))
            for stat in STAT_NAMES
        }

    # Earlier versions stored mainline EVs in multiples of four.
    legacy_evs = saved.get("effort", {})
    return {
        stat: min(
            32,
            1 + max(0, (int(legacy_evs.get(stat, 0)) - 4) // 8)
            if int(legacy_evs.get(stat, 0)) > 0
            else 0,
        )
        for stat in STAT_NAMES
    }


def _key(pokemon_name: str, field: str) -> str:
    slug = re.sub(r"\W+", "_", pokemon_name).strip("_")
    return f"pokemon_build_{slug}_{field}"


def _preset_snapshot(
    pokemon_name: str,
    saved: PokemonBuild,
    abilities: list[str],
    nature_names: list[str],
    item_names: list[str],
    move_options: list[str],
) -> dict:
    saved_stats = _load_stat_points(saved)
    nature_default = saved.get("nature", "指定なし")
    ability_default = saved.get("ability", abilities[0])
    item_default = saved.get("item", UNSPECIFIED_ITEM)
    if nature_default not in nature_names:
        nature_default = nature_names[0]
    if ability_default not in abilities:
        ability_default = abilities[0]
    if item_default not in item_names:
        item_default = item_names[0]
    saved_moves = ((saved.get("moves") or []) + [move_options[0]] * 4)[:4]
    nature = st.session_state.get(_key(pokemon_name, "nature"), nature_default)
    ability = st.session_state.get(_key(pokemon_name, "ability"), ability_default)
    item = st.session_state.get(_key(pokemon_name, "item"), item_default)
    return {
        "nature": nature if nature in nature_names else nature_default,
        "ability": ability if ability in abilities else ability_default,
        "item": item if item in item_names else item_default,
        "stat_points": {
            stat: min(32, max(0, int(st.session_state.get(
                _key(pokemon_name, f"stat_points_{stat}"), saved_stats[stat]
            ))))
            for stat in STAT_NAMES
        },
        "moves": [
            selected if selected in move_options else move_options[0]
            for index in range(4)
            for selected in [st.session_state.get(
                _key(pokemon_name, f"move_{index}"), saved_moves[index]
            )]
        ],
    }


def _apply_preset_build(
    pokemon_name: str,
    preset_build: dict,
    builds: PokemonBuildMap,
    abilities: list[str],
    nature_names: list[str],
    item_names: list[str],
    move_options: list[str],
) -> None:
    nature = preset_build.get("nature")
    if nature not in nature_names:
        nature = nature_names[0]
    ability = preset_build.get("ability")
    if ability not in abilities:
        ability = abilities[0]
    item = preset_build.get("item")
    if item not in item_names:
        item = item_names[0]

    raw_points = preset_build.get("stat_points", {})
    if not isinstance(raw_points, dict):
        raw_points = {}
    stat_points: StatPointValues = {}
    remaining = MAX_TOTAL_STAT_POINTS
    for stat in STAT_NAMES:
        try:
            points = int(raw_points.get(stat, 0))
        except (TypeError, ValueError):
            points = 0
        points = min(32, max(0, points), remaining)
        stat_points[stat] = points
        remaining -= points

    raw_moves = preset_build.get("moves", [])
    if not isinstance(raw_moves, list):
        raw_moves = []
    moves: list[str] = []
    for index in range(4):
        move = raw_moves[index] if index < len(raw_moves) else move_options[0]
        if not isinstance(move, str) or move not in move_options or move in moves:
            move = move_options[0]
        moves.append(move)

    applied: PokemonBuild = {
        "nature": nature,
        "ability": ability,
        "item": item,
        "stat_points": stat_points,
        "moves": moves,
    }
    builds[pokemon_name] = applied
    st.session_state["pokemon_builds"] = builds
    st.session_state[_key(pokemon_name, "nature")] = nature
    st.session_state[_key(pokemon_name, "ability")] = ability
    st.session_state[_key(pokemon_name, "item")] = item
    for stat, points in stat_points.items():
        st.session_state[_key(pokemon_name, f"stat_points_{stat}")] = points
    for index, move in enumerate(moves):
        st.session_state[_key(pokemon_name, f"move_{index}")] = move


@st.dialog("型プリセットを呼び出しますか？")
def _confirm_apply_build_preset(
    pokemon_name: str,
    preset: dict,
    builds: PokemonBuildMap,
    abilities: list[str],
    nature_names: list[str],
    item_names: list[str],
    move_options: list[str],
) -> None:
    st.write(f"編集中の{pokemon_name}の型を「{preset['name']}」に置き換えます。")
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        if st.button("呼び出す", type="primary", use_container_width=True):
            _apply_preset_build(
                pokemon_name,
                preset_build_for_pokemon(preset, pokemon_name) or {},
                builds,
                abilities,
                nature_names,
                item_names,
                move_options,
            )
            st.session_state["build_preset_notice"] = f"「{preset['name']}」を呼び出しました。"
            st.rerun(scope="app")
    with cancel_col:
        if st.button("キャンセル", use_container_width=True):
            st.rerun(scope="app")


@st.dialog("型プリセットを保存")
def _save_build_preset_dialog(
    client,
    user_id: str,
    pokemon_name: str,
    current_build: dict,
    presets: list[dict],
    selected_key: str,
) -> None:
    name_key = _key(pokemon_name, "preset_name")
    pending_key = _key(pokemon_name, "preset_overwrite_pending")
    pending = st.session_state.get(pending_key)
    if isinstance(pending, dict):
        st.warning(f"「{pending['name']}」はすでにあります。上書きしますか？")
        overwrite_col, cancel_col = st.columns(2)
        with overwrite_col:
            if st.button("上書きする", type="primary", use_container_width=True):
                try:
                    saved = save_build_preset(
                        client,
                        user_id,
                        pokemon_name,
                        pending["name"],
                        pending["build"],
                        preset_id=pending["id"],
                    )
                except BuildPresetError as error:
                    st.error(str(error))
                else:
                    st.session_state[selected_key] = saved["id"]
                    st.session_state["build_preset_notice"] = f"「{saved['name']}」を上書き保存しました。"
                    st.session_state.pop(pending_key, None)
                    st.session_state.pop(name_key, None)
                    st.rerun(scope="app")
        with cancel_col:
            if st.button("キャンセル", use_container_width=True):
                st.session_state.pop(pending_key, None)
                st.rerun(scope="app")
        return

    with st.form(_key(pokemon_name, "preset_save_form")):
        name = st.text_input("プリセット名", max_chars=50, key=name_key)
        submitted = st.form_submit_button("保存", type="primary", use_container_width=True)
    if not submitted:
        return
    name = name.strip()
    if not name:
        st.error("プリセット名を入力してください。")
        return
    existing = next((row for row in presets if row.get("name") == name), None)
    if existing:
        st.session_state[pending_key] = {
            "id": existing["id"],
            "name": name,
            "build": current_build,
        }
        st.rerun(scope="fragment")
        return
    try:
        saved = save_build_preset(client, user_id, pokemon_name, name, current_build)
    except BuildPresetError as error:
        st.error(str(error))
    else:
        st.session_state[selected_key] = saved["id"]
        st.session_state["build_preset_notice"] = f"「{saved['name']}」を保存しました。"
        st.session_state.pop(name_key, None)
        st.rerun(scope="app")


@st.dialog("型プリセットを削除しますか？")
def _confirm_delete_build_preset(
    client, user_id: str, pokemon_name: str, preset: dict, selected_key: str
) -> None:
    st.write(f"「{preset['name']}」を削除します。")
    delete_col, cancel_col = st.columns(2)
    with delete_col:
        if st.button("削除する", type="primary", use_container_width=True):
            try:
                delete_build_preset(client, user_id, preset["id"])
            except BuildPresetError as error:
                st.error(str(error))
            else:
                st.session_state[selected_key] = ""
                st.session_state["build_preset_notice"] = f"「{preset['name']}」を削除しました。"
                st.rerun(scope="app")
    with cancel_col:
        if st.button("キャンセル", use_container_width=True):
            st.rerun(scope="app")


def _render_build_preset_controls(
    client,
    user_id: str,
    pokemon_name: str,
    builds: PokemonBuildMap,
    saved: PokemonBuild,
    abilities: list[str],
    nature_names: list[str],
    item_names: list[str],
    move_options: list[str],
    roster: list[tuple[str, str, PokemonProfile]],
) -> None:
    try:
        presets = [
            preset
            for preset in list_build_presets(client, user_id, pokemon_name)
            if pokemon_name in preset_pokemon_names(preset)
        ]
    except BuildPresetError as error:
        st.error(str(error))
        return

    selected_key = _key(pokemon_name, "preset_selection")
    preset_ids = [row["id"] for row in presets]
    if st.session_state.get(selected_key, "") not in ["", *preset_ids]:
        st.session_state[selected_key] = ""

    with st.container(key="build_preset_controls", border=True):
        selector_col, apply_col, save_col, delete_col = st.columns(
            [2.2, 0.8, 1.1, 0.7], vertical_alignment="bottom", gap="small"
        )
        with selector_col:
            selected_id = st.selectbox(
                "保存済みプリセット",
                ["", *preset_ids],
                key=selected_key,
                format_func=lambda preset_id: (
                    "プリセットを選択"
                    if not preset_id
                    else next(row["name"] for row in presets if row["id"] == preset_id)
                ),
            )
        selected_preset = next(
            (row for row in presets if row["id"] == selected_id), None
        )
        with apply_col:
            apply_clicked = st.button(
                "呼び出す",
                key=_key(pokemon_name, "preset_apply"),
                disabled=selected_preset is None,
                use_container_width=True,
            )
        with save_col:
            save_clicked = st.button(
                "名前を付けて保存",
                key=_key(pokemon_name, "preset_save"),
                use_container_width=True,
            )
        with delete_col:
            delete_clicked = st.button(
                "削除",
                key=_key(pokemon_name, "preset_delete"),
                disabled=selected_preset is None,
                use_container_width=True,
            )
        if not presets:
            st.caption("このポケモンのプリセットはまだありません。")

    notice = st.session_state.pop("build_preset_notice", None)
    if notice:
        st.success(notice)

    if apply_clicked and selected_preset:
        _confirm_apply_build_preset(
            pokemon_name,
            selected_preset,
            builds,
            abilities,
            nature_names,
            item_names,
            move_options,
        )
    if save_clicked:
        roster_names = [name for _, name, _ in roster]
        roster_builds = {name: builds.get(name, {}) for name in roster_names}
        roster_builds[pokemon_name] = _preset_snapshot(
            pokemon_name,
            saved,
            abilities,
            nature_names,
            item_names,
            move_options,
        )
        _save_build_preset_dialog(
            client,
            user_id,
            pokemon_name,
            make_team_preset_build(roster_names, roster_builds),
            presets,
            selected_key,
        )
    if delete_clicked and selected_preset:
        _confirm_delete_build_preset(
            client, user_id, pokemon_name, selected_preset, selected_key
        )


def _selected_detail_roster(
    current_name: str, current_profile: PokemonProfile
) -> list[tuple[str, str, PokemonProfile]]:
    roster: list[tuple[str, str, PokemonProfile]] = []
    for slot in ("first", "second"):
        name = st.session_state.get(
            f"new_advice_{slot}_pokemon",
            st.session_state.get(f"{slot}_pokemon_select", ""),
        )
        if not isinstance(name, str) or name == PLACEHOLDER or name not in POKEMON:
            continue
        profile = POKEMON[name]
        roster.append((slot, name, {**profile, "image": pokemon_image_url(name, profile["image"])}))

    if not any(name == current_name for _, name, _ in roster):
        slot = st.session_state.get("pokemon_detail_slot", "first")
        slot = slot if slot in {"first", "second"} else "first"
        roster.append((slot, current_name, current_profile))
        if slot == "second":
            roster.sort(key=lambda entry: entry[0] != "first")
    return roster


def _adjust_stat_point(key: str, amount: int, max_value: int = 32) -> None:
    current = int(st.session_state.get(key, 0))
    st.session_state[key] = min(max_value, max(0, current + amount))


def _clamp_stat_point_slider(
    key: str, pokemon_name: str, stat_name: StatName
) -> None:
    current = int(st.session_state.get(key, 0))
    other_points = sum(
        int(st.session_state.get(_key(pokemon_name, f"stat_points_{other_stat}"), 0))
        for other_stat in STAT_NAMES
        if other_stat != stat_name
    )
    max_value = stat_point_slider_max(0, other_points)
    st.session_state[key] = min(current, max_value)


def _restore_detail_selection_from_url() -> None:
    """Restore the selected roster and active Pokémon after a browser reload."""
    first = st.query_params.get("first_pokemon", "")
    second = st.query_params.get("second_pokemon", "")
    selection = [first if first in POKEMON else "", second if second in POKEMON else ""]
    if any(selection):
        st.session_state["new_advice_pokemon_list"] = selection
        for slot, name in zip(("first", "second"), selection):
            if name:
                st.session_state[f"new_advice_{slot}_pokemon"] = name
                st.session_state[f"{slot}_pokemon_select"] = name

    pokemon_name = st.query_params.get("detail_pokemon", "")
    if pokemon_name not in POKEMON:
        pokemon_name = first if first in POKEMON else second
    if pokemon_name in POKEMON:
        profile = POKEMON[pokemon_name]
        st.session_state.pokemon_detail_target = pokemon_name
        st.session_state.pokemon_detail_profile = {
            **profile,
            "image": pokemon_image_url(pokemon_name, profile["image"]),
        }
        slot = st.query_params.get("detail_slot", "")
        if slot not in {"first", "second"}:
            slot = "second" if pokemon_name == second and second else "first"
        st.session_state.pokemon_detail_slot = slot


@st.fragment
def _render_stat_points_editor(
    pokemon_name: str,
    base_stats: list[int],
    nature: str,
    saved_stats: StatPointValues,
) -> tuple[StatPointValues, int]:
    nature_modifier = NATURE_MODIFIERS.get(nature)
    nature_display = escape(nature)
    if nature_modifier:
        nature_display += (
            f' <span class="nature-up">↑ {escape(nature_modifier[0])} ×1.1</span>'
            f' <span class="nature-down">↓ {escape(nature_modifier[1])} ×0.9</span>'
        )
    elif nature != "指定なし":
        nature_display += ' <span class="nature-neutral">補正なし</span>'

    st.markdown(
        '<div class="build-section-title">能力ポイント '
        f'<span class="count-pill">{nature_display}</span></div>',
        unsafe_allow_html=True,
    )

    column_widths = [0.17, 0.43, 0.17, 0.23]
    stat_header_cols = st.columns(column_widths, vertical_alignment="center")
    for column, title in zip(stat_header_cols, ("能力", "SP", "種族値", "実数値")):
        with column:
            st.markdown(f'<div class="stat-table-header">{title}</div>', unsafe_allow_html=True)

    for stat_name in STAT_NAMES:
        slider_key = _key(pokemon_name, f"stat_points_{stat_name}")
        st.session_state.setdefault(slider_key, int(saved_stats.get(stat_name, 0)))

    stat_points: StatPointValues = {
        stat_name: int(st.session_state[_key(pokemon_name, f"stat_points_{stat_name}")])
        for stat_name in STAT_NAMES
    }
    actual_stats = calculate_champions_stats(base_stats, stat_points, nature)
    nature_modifier = NATURE_MODIFIERS.get(nature)

    for stat_name, base_value in zip(STAT_NAMES, base_stats):
        other_stat_points = sum(
            stat_points[other_stat]
            for other_stat in STAT_NAMES
            if other_stat != stat_name
        )
        slider_max = stat_point_slider_max(stat_points[stat_name], other_stat_points)
        slider_disabled = slider_max == 0
        nature_marker = ""
        if nature_modifier and stat_name == nature_modifier[0]:
            nature_marker = '<span class="nature-mark nature-up">↑</span>'
        elif nature_modifier and stat_name == nature_modifier[1]:
            nature_marker = '<span class="nature-mark nature-down">↓</span>'
        stat_col, points_col, base_col, actual_col = st.columns(
            column_widths, vertical_alignment="center"
        )
        with stat_col:
            st.markdown(
                f'<div class="stat-name">{stat_name}{nature_marker}</div>',
                unsafe_allow_html=True,
            )
        with points_col:
            slider_key = _key(pokemon_name, f"stat_points_{stat_name}")
            minus_col, slider_col, plus_col = st.columns(
                [0.22, 0.56, 0.22], vertical_alignment="center", gap="small"
            )
            with minus_col:
                st.button(
                    "−",
                    key=_key(pokemon_name, f"stat_points_minus_{stat_name}"),
                    on_click=_adjust_stat_point,
                    args=(slider_key, -1),
                    disabled=stat_points[stat_name] <= 0,
                    use_container_width=True,
                )
            with slider_col:
                stat_points[stat_name] = st.slider(
                    f"{stat_name}能力ポイント",
                    min_value=0,
                    max_value=32,
                    step=1,
                    key=slider_key,
                    label_visibility="collapsed",
                    disabled=slider_disabled,
                    on_change=_clamp_stat_point_slider,
                    args=(slider_key, pokemon_name, stat_name),
                )
            with plus_col:
                st.button(
                    "+",
                    key=_key(pokemon_name, f"stat_points_plus_{stat_name}"),
                    on_click=_adjust_stat_point,
                    args=(slider_key, 1, slider_max),
                    disabled=stat_points[stat_name] >= slider_max,
                    use_container_width=True,
                )
        with base_col:
            st.markdown(f'<div class="base-stat">{base_value}</div>', unsafe_allow_html=True)
        with actual_col:
            st.markdown(
                f'<div class="actual-stat">{actual_stats[stat_name]}</div>',
                unsafe_allow_html=True,
            )

    total_stat_points = sum(stat_points.values())
    progress_percent = min(100, round(total_stat_points / MAX_TOTAL_STAT_POINTS * 100))
    st.markdown(
        '<div class="stat-points-total">'
        f'<div><span>ポイント合計</span><b>{total_stat_points} <small>/ {MAX_TOTAL_STAT_POINTS}</small></b></div>'
        f'<div class="stat-points-meter"><span style="width:{progress_percent}%"></span></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    st.caption("各能力は最大32ポイント")
    if total_stat_points > MAX_TOTAL_STAT_POINTS:
        st.error(f"能力ポイントの合計は{MAX_TOTAL_STAT_POINTS}以下にしてください。")
    return stat_points, total_stat_points


def render() -> None:
    configure_page(
        "推しポケラボ | 個体の詳細設定",
        "pokemon.css",
    )
    _restore_detail_selection_from_url()
    store = require_conversation_store()
    mount_tooltips()
    render_sidebar(store)
    pokemon_name = cast(str | None, st.session_state.get("pokemon_detail_target"))
    raw_pokemon = st.session_state.get("pokemon_detail_profile")
    if not pokemon_name or not raw_pokemon:
        st.warning("ポケモン選択画面から設定する相棒を選んでください。")
        if st.button("ポケモン選択へ戻る", type="primary"):
            st.switch_page("app_pages/pokemon_selection.py")
        return
    pokemon = cast(PokemonProfile, raw_pokemon)
    detail_roster = _selected_detail_roster(pokemon_name, pokemon)
    metadata = _fetch_species_metadata(pokemon_name)
    base_stats = metadata_stats(metadata, [])
    if len(base_stats) != len(STAT_NAMES):
        st.error("能力値データを取得できません。通信状態を確認して再読み込みしてください。")
        return
    abilities = _metadata_abilities(pokemon_name, metadata, [])
    if not abilities:
        st.error("特性データを取得できません。通信状態を確認して再読み込みしてください。")
        return
    move_names = _local_moves(pokemon_name, [])
    available_items = _load_local_options("items.json", "items")
    if not available_items:
        st.error("持ち物リストを読み込めません。")
        return
    nature_names = _load_local_options("natures.json", "natures")
    if not nature_names:
        st.error("性格リストを読み込めません。")
        return
    builds = cast(PokemonBuildMap, st.session_state.setdefault("pokemon_builds", {}))
    _deduplicate_build_items(
        [name for _, name, _ in detail_roster], builds
    )
    saved: PokemonBuild = builds.get(pokemon_name, {})
    saved_moves: list[str] = (saved.get("moves") or []) + [""] * 4
    saved_stats = _load_stat_points(saved)

    is_mega = _is_mega_pokemon(pokemon_name)
    mega_stone = _mega_stone_for_pokemon(pokemon_name)
    unavailable_mega_stone = "\u5bfe\u5fdc\u3059\u308b\u30e1\u30ac\u30b9\u30c8\u30fc\u30f3\u304c\u3042\u308a\u307e\u305b\u3093"
    item_names = [mega_stone] if mega_stone else (
        [unavailable_mega_stone]
        if is_mega
        else [item for item in available_items if item not in _mega_stone_names()]
    )
    other_item = _other_roster_item(pokemon_name, detail_roster, builds)
    if other_item in item_names and other_item != UNSPECIFIED_ITEM:
        item_names = [item for item in item_names if item != other_item]
    move_options = ["指定しない", *move_names]

    title_back, title_text = st.columns(
        [0.14, 0.86], gap="small", vertical_alignment="center"
    )
    with title_back:
        if st.button(
            "戻る",
            icon=":material/arrow_back:",
            help="ポケモン選択に戻る",
            type="tertiary",
            width="content",
            key="pokemon_detail_back",
        ):
            st.switch_page("app_pages/pokemon_selection.py")
    with title_text:
        st.markdown(
            '<h1 class="page-title">相棒の型を組み立てよう。</h1>'
            '<p class="page-description">能力ポイントを調整し、性格や技を選んで相談内容を整えます。</p>',
            unsafe_allow_html=True,
        )

    with st.container(key="build_editor_card"):
        with st.container(key="build_identity_card"):
            pokemon_identity_cards(
                detail_roster,
                pokemon_name,
                key="pokemon_detail_identity",
            )
            if st.session_state.pop("pokemon_detail_add_partner_requested", False):
                st.switch_page("app_pages/pokemon_selection.py")
        _render_build_preset_controls(
            store.client,
            store.user_id,
            pokemon_name,
            builds,
            saved,
            abilities,
            nature_names,
            item_names,
            move_options,
            detail_roster,
        )
        nature_col, ability_col, item_col = st.columns(3, gap="medium")
        with nature_col:
            saved_nature = saved.get("nature", "指定なし")
            nature_key = _key(pokemon_name, "nature")
            nature_value = st.session_state.get(nature_key, saved_nature)
            if nature_value not in nature_names:
                nature_value = saved_nature if saved_nature in nature_names else nature_names[0]
            nature = image_selectbox(
                "性格",
                nature_names,
                nature_value,
                {},
                key=nature_key,
                option_modifiers={
                    name: modifier
                    for name, modifier in NATURE_MODIFIERS.items()
                    if name in nature_names
                },
                neutral_options=[
                    name
                    for name in nature_names
                    if name != "指定なし" and name not in NATURE_MODIFIERS
                ],
                reserve_image_space=False,
            )
            st.session_state[nature_key] = nature
        with ability_col:
            saved_ability = saved.get("ability", abilities[0])
            ability_key = _key(pokemon_name, "ability")
            ability_value = st.session_state.get(ability_key, saved_ability)
            if ability_value not in abilities:
                ability_value = saved_ability if saved_ability in abilities else abilities[0]
            ability = image_selectbox(
                "特性",
                abilities,
                ability_value,
                {},
                key=ability_key,
                tooltip_kind="abilities",
                reserve_image_space=False,
            )
            st.session_state[ability_key] = ability
        with item_col:
            saved_item = saved.get("item", "指定しない")
            if is_mega:
                # 保存済みの別アイテムがあっても、石以外が選択状態にならないよう補正する。
                saved_item = mega_stone or unavailable_mega_stone
                st.session_state[_key(pokemon_name, "item")] = saved_item
            item_key = _key(pokemon_name, "item")
            item_value = st.session_state.get(item_key, saved_item)
            if item_value not in item_names:
                item_value = saved_item if saved_item in item_names else item_names[0]
            item = image_selectbox(
                "\u6301\u3061\u7269",
                item_names,
                item_value,
                {name: icon for name in item_names if (icon := item_icon_data_url(name))},
                key=item_key,
                tooltip_kind="items",
                disabled=is_mega and not mega_stone,
            )
            st.session_state[item_key] = item

        build_left, build_right = st.columns([1.2, 0.8], gap="medium")
        with build_left:
            with st.container(key="stat_editor_panel"):
                stat_points, total_stat_points = _render_stat_points_editor(
                    pokemon_name, base_stats, nature, saved_stats
                )

        with build_right:
            with st.container(key="build_move_panel"):
                st.markdown(
                    '<div class="build-section-title move-section-title">技を選ぶ</div>',
                    unsafe_allow_html=True,
                )
                (
                    move_icon_sources,
                    move_details,
                    move_categories,
                    move_tags,
                ) = _move_picker_metadata(move_names)
                move_keys = [
                    _key(pokemon_name, f"move_{index}") for index in range(4)
                ]
                # Repair duplicate values from saved builds or stale widget state.
                seen_moves: set[str] = set()
                for index, move_key in enumerate(move_keys):
                    selected = st.session_state.get(move_key, saved_moves[index])
                    if selected not in move_options or selected in seen_moves:
                        selected = "指定しない"
                    st.session_state[move_key] = selected
                    if selected != "指定しない":
                        seen_moves.add(selected)

                moves = []
                for index in range(4):
                    move_key = move_keys[index]
                    selected_elsewhere = {
                        st.session_state[key]
                        for other_index, key in enumerate(move_keys)
                        if other_index != index
                        and st.session_state[key] != "指定しない"
                    }
                    available_moves = [
                        move
                        for move in move_options
                        if move == "指定しない" or move not in selected_elsewhere
                    ]
                    selected_move = image_selectbox(
                        f"技{index + 1}",
                        available_moves,
                        st.session_state[move_key],
                        move_icon_sources,
                        key=move_key,
                        tooltip_kind="moves",
                        option_details=move_details,
                        option_categories=move_categories,
                        option_tags=move_tags,
                        reserve_image_space=False,
                        hide_label=True,
                    )
                    st.session_state[move_key] = selected_move
                    moves.append(selected_move)

                selected_moves = [move for move in moves if move != "指定しない"]
                move_summary = "、".join(selected_moves) if selected_moves else "技はまだ選択されていません。"
            consult_button_slot = st.empty()

    build: PokemonBuild = {
        "nature": nature,
        "ability": ability,
        "item": item,
        "stat_points": stat_points,
        "actual_stats": calculate_champions_stats(
            base_stats, stat_points, nature
        ),
        "untrained_stats": calculate_champions_stats(
            base_stats, {}, nature
        ),
        "moves": moves,
    }
    # Save each rendered build as a draft so carousel navigation keeps edits.
    builds[pokemon_name] = build

    with st.container(key="build_actions"):
        if consult_button_slot.button(
            "この内容で相談する　→",
            type="primary",
            use_container_width=True,
        ):
            if is_mega and not mega_stone:
                # 対応する石がデータにない場合、別アイテムでビルドを保存させない。
                st.error(unavailable_mega_stone)
            elif total_stat_points > MAX_TOTAL_STAT_POINTS:
                st.error(
                    f"能力ポイントの合計を{MAX_TOTAL_STAT_POINTS}以下にしてください。"
                )
            else:
                first_selected = st.session_state.get(
                    "new_advice_first_pokemon",
                    st.session_state.get("first_pokemon_select", ""),
                )
                second_selected = st.session_state.get(
                    "new_advice_second_pokemon",
                    st.session_state.get("second_pokemon_select", ""),
                )
                if (
                    st.session_state.get("pokemon_detail_slot") == "second"
                    and first_selected
                    and first_selected != PLACEHOLDER
                ):
                    first_pokemon = first_selected
                    second_pokemon = pokemon_name
                else:
                    first_pokemon = pokemon_name
                    second_pokemon = (
                        second_selected
                        if second_selected not in ("", PLACEHOLDER, pokemon_name)
                        else ""
                    )
                selected_names = [
                    name
                    for name in (first_pokemon, second_pokemon)
                    if name and name != PLACEHOLDER
                ]
                _deduplicate_build_items(selected_names, builds)
                conversation_builds = {}
                for name in selected_names:
                    saved_build = builds.get(name)
                    if not isinstance(saved_build, dict):
                        conversation_builds[name] = {}
                        continue
                    conversation_builds[name] = {
                        **saved_build,
                        "moves": [
                            move for move in (saved_build.get("moves") or [])
                            if move != PLACEHOLDER
                        ],
                    }
                try:
                    conversation = create_pokemon_conversation(
                        store,
                        (first_pokemon, second_pokemon),
                        builds=conversation_builds,
                    )
                except ConversationError as error:
                    st.error(str(error))
                else:
                    open_conversation(conversation["id"], opening_for=store.user_id)

    st.markdown(
        f'<div class="api-attribution">{API_ATTRIBUTION}</div>',
        unsafe_allow_html=True,
    )


render()
