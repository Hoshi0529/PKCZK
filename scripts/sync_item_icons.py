"""Download/crop Pokémon Showdown item icons for the local UI bundle."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ITEMS_PATH = ROOT / "data" / "items.json"
ITEM_IDS_PATH = ROOT / "data" / "item_showdown_ids.json"
OUTPUT_DIR = ROOT / "ui" / "assets" / "items"
ITEM_ICON_INDEX = "https://play.pokemonshowdown.com/sprites/itemicons/"
ITEM_ICON_SHEET = "https://play.pokemonshowdown.com/sprites/itemicons-sheet.png"
SHOWDOWN_ITEMS = "https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data/items.ts"
ICON_SIZE = 24


class _PngLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.filenames: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if not href:
            return
        filename = unquote(urlparse(href).path.rsplit("/", 1)[-1])
        if filename.lower().endswith(".png"):
            self.filenames.add(filename)


def _download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "PKCZK item icon asset sync"})
    with urlopen(request, timeout=20) as response:
        return response.read()


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _read_spritenums(source: str) -> dict[str, int]:
    result: dict[str, int] = {}
    current_item: str | None = None
    for line in source.splitlines():
        item_match = re.match(r"^\t([a-z0-9]+):\s*\{", line)
        if item_match:
            current_item = item_match.group(1)
            continue
        sprite_match = re.match(r"^\s+spritenum:\s*(\d+)\s*,", line)
        if current_item and sprite_match:
            result[current_item] = int(sprite_match.group(1))
    return result


def _save_png(path: Path, contents: bytes) -> bool:
    try:
        with Image.open(BytesIO(contents)) as image:
            image.load()
            image.convert("RGBA").save(path, format="PNG", optimize=True)
        return True
    except (OSError, ValueError):
        return False


def main() -> int:
    items = json.loads(ITEMS_PATH.read_text(encoding="utf-8"))["items"]
    item_ids: dict[str, str] = json.loads(ITEM_IDS_PATH.read_text(encoding="utf-8"))

    listing = _PngLinks()
    listing.feed(_download(ITEM_ICON_INDEX).decode("utf-8", errors="replace"))
    filenames_by_id: dict[str, list[str]] = {}
    for filename in listing.filenames:
        filenames_by_id.setdefault(_normalize(Path(filename).stem), []).append(filename)

    downloads: dict[str, tuple[str, str]] = {}
    unresolved: list[tuple[str, str]] = []
    for item_name in items:
        item_id = item_ids.get(item_name)
        if not isinstance(item_id, str) or not item_id:
            continue
        candidates = filenames_by_id.get(_normalize(item_id), [])
        if candidates:
            filename = min(candidates, key=lambda name: (name != f"{item_id}.png", name))
            downloads[item_id] = (filename, urljoin(ITEM_ICON_INDEX, filename))
        else:
            unresolved.append((item_name, item_id))

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    saved_ids: set[str] = set()
    with ThreadPoolExecutor(max_workers=8) as pool:
        pending = {
            pool.submit(_download, url): (item_id, filename)
            for item_id, (filename, url) in downloads.items()
        }
        for future in as_completed(pending):
            item_id, _filename = pending[future]
            try:
                contents = future.result()
            except OSError:
                continue
            if _save_png(OUTPUT_DIR / f"{item_id}.png", contents):
                saved_ids.add(item_id)

    sheet_needed = [
        (name, item_id)
        for name, item_id in unresolved
        if item_id not in saved_ids
    ]
    if sheet_needed:
        source = _download(SHOWDOWN_ITEMS).decode("utf-8", errors="replace")
        spritenums = _read_spritenums(source)
        sheet_bytes = _download(ITEM_ICON_SHEET)
        with Image.open(BytesIO(sheet_bytes)) as source_sheet:
            sheet = source_sheet.convert("RGBA")
        if sheet.width % ICON_SIZE or sheet.height % ICON_SIZE:
            raise ValueError(f"Unexpected item icon sheet dimensions: {sheet.size}")
        columns = sheet.width // ICON_SIZE
        for _name, item_id in sheet_needed:
            spritenum = spritenums.get(item_id)
            if spritenum is None:
                continue
            x = (spritenum % columns) * ICON_SIZE
            y = (spritenum // columns) * ICON_SIZE
            if x + ICON_SIZE > sheet.width or y + ICON_SIZE > sheet.height:
                continue
            crop = sheet.crop((x, y, x + ICON_SIZE, y + ICON_SIZE))
            crop.save(OUTPUT_DIR / f"{item_id}.png", format="PNG", optimize=True)
            saved_ids.add(item_id)

    expected_ids = {
        item_ids[name]
        for name in items
        if isinstance(item_ids.get(name), str) and item_ids[name]
    }
    missing_ids = sorted(expected_ids - saved_ids)
    print(f"Saved {len(saved_ids)} item icons in {OUTPUT_DIR}")
    if missing_ids:
        print("No source icon found for: " + ", ".join(missing_ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
