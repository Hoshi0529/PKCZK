from base64 import b64encode
from functools import lru_cache
from html import escape

from ui.pokemon_catalog import DATA_DIR


TYPE_ICONS = {
    "あく": "Dark", "いわ": "Rock", "かくとう": "Fighting", "くさ": "Grass",
    "こおり": "Ice", "じめん": "Ground", "でんき": "Electric", "どく": "Poison",
    "はがね": "Steel", "ひこう": "Flying", "ほのお": "Fire", "みず": "Water",
    "むし": "Bug", "エスパー": "Psychic", "ゴースト": "Ghost", "ドラゴン": "Dragon",
    "ノーマル": "Normal", "フェアリー": "Fairy",
}


@lru_cache(maxsize=18)
def type_icon_data_url(name: str) -> str | None:
    icon_name = TYPE_ICONS.get(name)
    if not icon_name:
        return None
    path = DATA_DIR / "type_icons" / f"{icon_name}.png"
    try:
        data = b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None
    return f"data:image/png;base64,{data}"


@lru_cache(maxsize=18)
def _type_badge(name: str) -> str:
    icon = type_icon_data_url(name)
    image = f'<img src="{icon}" width="24" height="24" alt="">' if icon else ""
    return f'<span class="selection-type">{image}{escape(name)}</span>'


def type_badges(types: str) -> str:
    return "".join(_type_badge(name.strip()) for name in types.split("/") if name.strip())
