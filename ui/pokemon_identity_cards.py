"""Clickable identity cards for switching the Pokémon build editor."""

from collections.abc import Sequence

import streamlit as st

from ui.tooltips import pokemon_content

from ui.pokemon_types import PokemonProfile
from ui.type_icons import type_icon_data_url


_HTML = '<div class="pokemon-identity-grid" data-cards></div>'

_CSS = """
.lab-info { display: inline-block; width: 24px; text-align: center; color: #237b61; cursor: help; }
.lab-info::after { content: "ⓘ"; }
:host {
  display: block;
  color: var(--ink, #263d38);
  font-family: "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif;
}
.pokemon-identity-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.pokemon-identity-card,
.pokemon-identity-add {
  box-sizing: border-box;
  display: flex;
  width: 100%;
  min-width: 0;
  min-height: 100px;
  align-items: center;
  gap: 14px;
  padding: 10px 14px;
  border: 1px solid #dfeae1;
  border-radius: 11px;
  background: rgb(255 255 255 / 78%);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 120ms ease, border-color 120ms ease, box-shadow 120ms ease;
}
.pokemon-identity-card:hover,
.pokemon-identity-card[aria-pressed="true"] {
  border-color: #a8cdb5;
  background: #fff;
  box-shadow: inset 0 0 0 1px rgb(35 123 97 / 8%);
}
.pokemon-identity-card:focus-visible,
.pokemon-identity-add:focus-visible {
  outline: 3px solid var(--green, #237b61);
  outline-offset: 2px;
}
.pokemon-identity-image {
  width: 72px;
  height: 72px;
  flex: 0 0 72px;
  object-fit: contain;
}
.pokemon-identity-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}
.pokemon-identity-eyebrow {
  color: #839189;
  font-size: 13px;
  font-weight: 650;
}
.pokemon-identity-name {
  overflow-wrap: anywhere;
  color: var(--ink, #263d38);
  font-size: 17px;
  font-weight: 750;
}
.pokemon-identity-type {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  color: #718078;
  font-size: 14px;
}
.pokemon-identity-type-part {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}
.pokemon-identity-type-part img {
  width: 20px;
  height: 20px;
  object-fit: contain;
}
.pokemon-identity-add {
  justify-content: center;
  border-style: dashed;
  background: rgb(255 255 255 / 48%);
  color: #718078;
  text-align: center;
}
.pokemon-identity-add:hover {
  border-color: #8bb99d;
  background: #fff;
}
@media (max-width: 700px) {
  .pokemon-identity-grid {
    grid-template-columns: 1fr;
  }
}
"""

_JS = r"""
export default function(component) {
  const { data, parentElement, setStateValue } = component;
  const root = parentElement.querySelector('[data-cards]');
  if (!root) return;

  root.replaceChildren();
  const cards = Array.isArray(data.cards) ? data.cards : [];

  for (const [index, card] of cards.entries()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'pokemon-identity-card';
    button.setAttribute('aria-pressed', String(card.slot === data.selected));
    button.setAttribute('aria-label', `${card.name}の個体詳細を設定`);

    const image = document.createElement('img');
    image.className = 'pokemon-identity-image';
    image.src = String(card.image || '');
    image.alt = '';
    image.width = 72;
    image.height = 72;
    image.decoding = 'async';
    image.onerror = () => image.remove();
    button.appendChild(image);

    const copy = document.createElement('span');
    copy.className = 'pokemon-identity-copy';
    const eyebrow = document.createElement('span');
    eyebrow.className = 'pokemon-identity-eyebrow';
    eyebrow.textContent = card.slot === data.selected ? '編集中のポケモン' : 'パートナー';
    const name = document.createElement('span');
    name.className = 'pokemon-identity-name';
    name.dataset.labTip = card.tooltip;
    name.textContent = String(card.name || '');
    const info = document.createElement('span');
    info.className = 'lab-info';
    name.appendChild(info);
    const type = document.createElement('span');
    type.className = 'pokemon-identity-type';
    if (card.number) {
      const number = document.createElement('span');
      number.textContent = String(card.number);
      type.appendChild(number);
    }
    const types = Array.isArray(card.types) ? card.types : [];
    for (const [typeIndex, typeInfo] of types.entries()) {
      if (typeIndex > 0) type.appendChild(document.createTextNode('/'));
      const part = document.createElement('span');
      part.className = 'pokemon-identity-type-part';
      if (typeInfo.icon) {
        const icon = document.createElement('img');
        icon.src = String(typeInfo.icon);
        icon.alt = '';
        icon.width = 20;
        icon.height = 20;
        icon.decoding = 'async';
        part.appendChild(icon);
      }
      const label = document.createElement('span');
      label.textContent = String(typeInfo.name || '');
      part.appendChild(label);
      type.appendChild(part);
    }
    copy.append(eyebrow, name, type);
    button.appendChild(copy);
    button.addEventListener('click', () => setStateValue('selected', card.slot));
    root.appendChild(button);
  }

  if (data.showAddCard) {
    const add = document.createElement('button');
    add.type = 'button';
    add.className = 'pokemon-identity-add';
    add.textContent = '2匹目を追加';
    add.addEventListener('click', () => setStateValue('selected', '__add_partner__'));
    root.appendChild(add);
  }
}
"""


@st.cache_resource(show_spinner=False)
def _get_component():
    return st.components.v2.component(
        "pokemon_identity_cards",
        html=_HTML,
        css=_CSS,
        js=_JS,
        isolate_styles=True,
    )


def pokemon_identity_cards(
    roster: Sequence[tuple[str, str, PokemonProfile]],
    selected_name: str,
    *,
    key: str,
) -> None:
    cards = [
        {
            "slot": slot,
            "tooltip": pokemon_content(name, profile),
            "name": name,
            "image": profile["image"],
            "number": profile["number"],
            "types": [
                {
                    "name": type_name.strip(),
                    "icon": type_icon_data_url(type_name.strip()),
                }
                for type_name in profile["type"].split("/")
                if type_name.strip()
            ],
        }
        for slot, name, profile in roster
    ]
    selected_slot = next(
        (slot for slot, name, _ in roster if name == selected_name),
        roster[0][0] if roster else "",
    )
    component_key = f"{key}_cards"
    cards_by_slot = {slot: (name, profile) for slot, name, profile in roster}

    def sync_selection() -> None:
        state = st.session_state.get(component_key)
        if not isinstance(state, dict):
            return
        selected = state.get("selected")
        if selected == "__add_partner__":
            st.session_state.pokemon_detail_add_partner_requested = True
            return
        if not isinstance(selected, str) or selected not in cards_by_slot:
            return
        name, profile = cards_by_slot[selected]
        st.session_state.pokemon_detail_slot = selected
        st.session_state.pokemon_detail_target = name
        st.session_state.pokemon_detail_profile = profile
        st.query_params["detail_pokemon"] = name
        st.query_params["detail_slot"] = selected

    _get_component()(
        data={
            "cards": cards,
            "selected": selected_slot,
            "showAddCard": len(cards) < 2,
        },
        default={"selected": selected_slot},
        key=component_key,
        width="stretch",
        height="content",
        on_selected_change=sync_selection,
    )
