"""Image-aware select control for held items."""

from collections.abc import Sequence

import streamlit as st


_HTML = """
<div class="item-picker">
  <label class="item-picker-label" data-label></label>
  <div class="item-picker-control">
    <button class="item-picker-trigger" type="button" aria-haspopup="listbox"
      aria-expanded="false">
      <span class="item-picker-value" data-value></span>
      <span class="item-picker-arrow" aria-hidden="true"></span>
    </button>
    <div class="item-picker-menu" data-menu hidden>
      <input class="item-picker-search" data-search type="search"
        autocomplete="off" spellcheck="false" />
      <div class="item-picker-options" data-options role="listbox"></div>
    </div>
  </div>
</div>
"""

_CSS = """
:host {
  display: block;
  color: var(--ink, #263d38);
  font-family: "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif;
}
.item-picker-label {
  display: block;
  margin: 0 0 0.5rem;
  color: inherit;
  font-size: 0.875rem;
  line-height: 1.5;
}
.item-picker-control {
  position: relative;
  width: 100%;
}
.item-picker-trigger {
  display: flex;
  width: 100%;
  min-height: 37px;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.375rem 0.75rem;
  border: 1px solid var(--line, #e6ebe5);
  border-radius: 9px;
  background: #fff;
  color: inherit;
  font: inherit;
  font-size: 16px;
  text-align: left;
  cursor: pointer;
}
.item-picker-trigger:focus-visible,
.item-picker-search:focus-visible,
.item-picker-option:focus-visible {
  outline: 2px solid var(--green, #237b61);
  outline-offset: 1px;
}
.item-picker-trigger:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.item-picker-value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.item-picker-arrow {
  width: 0.5rem;
  height: 0.5rem;
  flex: 0 0 auto;
  transform: translateY(-2px) rotate(45deg);
  border-right: 2px solid currentColor;
  border-bottom: 2px solid currentColor;
}
.item-picker-trigger[aria-expanded="true"] .item-picker-arrow {
  transform: translateY(2px) rotate(225deg);
}
.item-picker-menu {
  position: absolute;
  z-index: 1000;
  top: calc(100% + 4px);
  left: 0;
  width: 100%;
  overflow: hidden;
  border: 1px solid var(--line, #e6ebe5);
  border-radius: 9px;
  background: #fff;
  box-shadow: 0 4px 14px rgb(0 0 0 / 14%);
}
.item-picker-menu[hidden] {
  display: none;
}
.item-picker-search {
  box-sizing: border-box;
  width: calc(100% - 16px);
  min-height: 36px;
  margin: 8px;
  padding: 5px 9px;
  border: 1px solid var(--line, #e6ebe5);
  border-radius: 7px;
  background: #fff;
  color: inherit;
  font: inherit;
  font-size: 14px;
}
.item-picker-options {
  max-height: 280px;
  overflow-y: auto;
  padding: 0 4px 4px;
}
.item-picker-option {
  display: flex;
  width: 100%;
  min-height: 36px;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: inherit;
  font: inherit;
  font-size: 15px;
  text-align: left;
  cursor: pointer;
}
.item-picker-option:hover,
.item-picker-option[data-active="true"] {
  background: #f1f5f1;
}
.item-picker-option[aria-selected="true"] {
  background: #eaf4ec;
  color: var(--green, #237b61);
  font-weight: 600;
}
.item-picker-option img,
.item-picker-icon-placeholder {
  box-sizing: border-box;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  object-fit: contain;
}
.item-picker-icon-placeholder {
  display: inline-block;
}
.item-picker-empty {
  margin: 0;
  padding: 10px 12px;
  color: #829088;
  font-size: 14px;
}
"""

_JS = r"""
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector('.item-picker');
  if (!root) return;

  const label = root.querySelector('[data-label]');
  const trigger = root.querySelector('.item-picker-trigger');
  const value = root.querySelector('[data-value]');
  const menu = root.querySelector('[data-menu]');
  const search = root.querySelector('[data-search]');
  const optionsNode = root.querySelector('[data-options]');
  const wasOpen = !menu.hidden;
  const oldQuery = search.value;
  const selected = typeof data.value === 'string' ? data.value : '';

  label.textContent = data.label || '';
  value.textContent = selected;
  trigger.disabled = Boolean(data.disabled);
  trigger.setAttribute('aria-label', `${data.label || ''}: ${selected}`);
  trigger.setAttribute('aria-expanded', String(wasOpen && !data.disabled));
  menu.hidden = !wasOpen || Boolean(data.disabled);
  search.setAttribute('aria-label', `${data.label || '候補'}を検索`);
  search.placeholder = '名前で検索';
  search.value = oldQuery;

  const choices = Array.isArray(data.options) ? data.options : [];
  let activeIndex = -1;

  function renderOptions(query = search.value) {
    const normalizedQuery = query.trim().toLocaleLowerCase();
    const matching = choices.filter((option) =>
      String(option.label).toLocaleLowerCase().includes(normalizedQuery)
    );
    optionsNode.replaceChildren();

    if (matching.length === 0) {
      const empty = document.createElement('p');
      empty.className = 'item-picker-empty';
      empty.textContent = '候補がありません';
      optionsNode.appendChild(empty);
      activeIndex = -1;
      return;
    }

    matching.forEach((option, index) => {
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'item-picker-option';
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', String(option.label === selected));
      row.dataset.active = String(index === activeIndex);

      if (option.image) {
        const image = document.createElement('img');
        image.src = option.image;
        image.alt = '';
        image.width = 28;
        image.height = 28;
        image.loading = 'lazy';
        image.decoding = 'async';
        image.onerror = () => image.replaceWith(makePlaceholder());
        row.appendChild(image);
      } else {
        row.appendChild(makePlaceholder());
      }

      const name = document.createElement('span');
      name.textContent = String(option.label);
      row.appendChild(name);
      row.addEventListener('mouseenter', () => {
        activeIndex = index;
        updateActiveRow();
      });
      row.addEventListener('click', () => {
        menu.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
        trigger.focus();
        if (option.label !== selected) setTriggerValue('select', option.label);
      });
      optionsNode.appendChild(row);
    });

    function makePlaceholder() {
      const placeholder = document.createElement('span');
      placeholder.className = 'item-picker-icon-placeholder';
      placeholder.setAttribute('aria-hidden', 'true');
      return placeholder;
    }
  }

  function updateActiveRow() {
    optionsNode.querySelectorAll('.item-picker-option').forEach((row, index) => {
      row.dataset.active = String(index === activeIndex);
      if (index === activeIndex) row.scrollIntoView({ block: 'nearest' });
    });
  }

  function closeMenu() {
    menu.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
  }

  trigger.onclick = () => {
    if (trigger.disabled) return;
    const shouldOpen = menu.hidden;
    menu.hidden = !shouldOpen;
    trigger.setAttribute('aria-expanded', String(shouldOpen));
    if (shouldOpen) {
      renderOptions('');
      search.value = '';
      search.focus();
    }
  };

  trigger.onkeydown = (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      menu.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      renderOptions('');
      search.value = '';
      search.focus();
    }
  };

  search.oninput = () => {
    activeIndex = -1;
    renderOptions();
  };
  search.onkeydown = (event) => {
    const rows = optionsNode.querySelectorAll('.item-picker-option');
    if (event.key === 'Escape') {
      event.preventDefault();
      closeMenu();
      trigger.focus();
    } else if (event.key === 'ArrowDown' && rows.length) {
      event.preventDefault();
      activeIndex = Math.min(activeIndex + 1, rows.length - 1);
      updateActiveRow();
    } else if (event.key === 'ArrowUp' && rows.length) {
      event.preventDefault();
      activeIndex = Math.max(activeIndex - 1, 0);
      updateActiveRow();
    } else if (event.key === 'Enter' && activeIndex >= 0 && rows[activeIndex]) {
      event.preventDefault();
      rows[activeIndex].click();
    }
  };

  renderOptions(oldQuery);

  const handleOutsidePointer = (event) => {
    const eventPath = event.composedPath();
    if (!eventPath.includes(root)) closeMenu();
  };
  document.addEventListener('pointerdown', handleOutsidePointer);
  return () => document.removeEventListener('pointerdown', handleOutsidePointer);
}
"""


@st.cache_resource(show_spinner=False)
def _get_component():
    return st.components.v2.component(
        "pokemon_item_picker",
        html=_HTML,
        css=_CSS,
        js=_JS,
        isolate_styles=True,
    )


def image_selectbox(
    label: str,
    options: Sequence[str],
    value: str,
    image_sources: dict[str, str],
    *,
    key: str,
    disabled: bool = False,
) -> str:
    """Render a selectbox-like control with images beside each option."""
    component_options = [
        {"label": option, "image": image_sources.get(option)} for option in options
    ]
    result = _get_component()(
        data={
            "label": label,
            "options": component_options,
            "value": value,
            "disabled": disabled,
        },
        default={"select": None},
        key=f"{key}_image_select",
        width="stretch",
        height="content",
        on_select_change=lambda: None,
    )
    selected = result.get("select")
    return selected if isinstance(selected, str) and selected in options else value
