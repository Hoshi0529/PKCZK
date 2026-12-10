import base64
import re
from functools import lru_cache
from pathlib import Path

from ui.pokemon_catalog import ITEM_SHOWDOWN_IDS


ITEM_ICON_DIR = Path(__file__).resolve().parent / "assets" / "items"


@lru_cache(maxsize=256)
def _load_item_image_data(item_id: str) -> str | None:
    if not re.fullmatch(r"[a-z0-9]+", item_id):
        return None
    try:
        image = (ITEM_ICON_DIR / f"{item_id}.png").read_bytes()
    except OSError:
        return None
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii")


def item_icon_data_url(item_name: str) -> str | None:
    item_id = ITEM_SHOWDOWN_IDS.get(item_name)
    return _load_item_image_data(item_id) if isinstance(item_id, str) else None
