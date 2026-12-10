import base64
import json
from dataclasses import dataclass
from functools import lru_cache

from back.move_stats import move_showdown_id, move_stats
from ui.pokemon_catalog import DATA_DIR
from ui.type_icons import type_icon_data_url


def _read_move_metadata() -> dict:
    try:
        result = json.loads((DATA_DIR / "move_metadata.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    moves = result.get("moves") if isinstance(result, dict) else None
    return moves if isinstance(moves, dict) else {}


MOVE_METADATA = _read_move_metadata()
MOVE_CATEGORY_ICON_DIR = DATA_DIR / "move_category_icons"
CATEGORY_LABELS = {"Physical": "物理", "Special": "特殊", "Status": "変化"}


@dataclass(frozen=True)
class MoveDisplay:
    type_name: str
    type_icon: str | None
    category: str
    category_icon: str | None
    details: tuple[str, str, str]
    tags: list[str] | None


@lru_cache(maxsize=3)
def _load_move_category_icon_data(category: str | None) -> str | None:
    if category not in {"Physical", "Special", "Status"}:
        return None
    try:
        image = (MOVE_CATEGORY_ICON_DIR / f"{category}.png").read_bytes()
    except OSError:
        return None
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")


def move_display(name: str) -> MoveDisplay:
    stats = move_stats(name) or {}
    move_id = stats.get("move_id") or move_showdown_id(name)
    metadata = MOVE_METADATA.get(move_id, {})
    if not isinstance(metadata, dict):
        metadata = {}
    raw_category = metadata.get("category")
    category_id = raw_category if isinstance(raw_category, str) else None
    category = CATEGORY_LABELS.get(category_id, "未確認")
    category_icon = _load_move_category_icon_data(category_id)

    power_kind = stats.get("power_kind")
    if power_kind == "fixed" and type(stats.get("power")) is int:
        power = str(stats["power"])
    else:
        power = {
            "status": "—",
            "variable": "可変",
            "direct_damage": "固定ダメージ",
            "ohko": "一撃必殺",
            "damage_or_heal": "可変",
        }.get(power_kind, "未確認")

    accuracy_kind = stats.get("accuracy_kind")
    if accuracy_kind == "percent" and type(stats.get("accuracy")) is int:
        accuracy = f"{stats['accuracy']}%"
    else:
        accuracy = {
            "always_hit": "必中",
            "no_check": "—",
        }.get(accuracy_kind, "未確認")

    pp_value = metadata.get("pp")
    pp = str(pp_value) if type(pp_value) is int and pp_value > 0 else "未確認"
    raw_type = stats.get("type_ja")
    type_name = raw_type if isinstance(raw_type, str) else ""
    raw_tags = metadata.get("tags")
    tags = [tag for tag in raw_tags if isinstance(tag, str) and tag] if isinstance(raw_tags, list) else None
    return MoveDisplay(
        type_name, type_icon_data_url(type_name), category, category_icon,
        (f"威力：{power}", f"命中率：{accuracy}", f"PP：{pp}"), tags,
    )
