"""Image-aware select control for held items."""

from collections.abc import Sequence

import streamlit as st

from ui.tooltips import entity_content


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
.lab-info { display: inline-block; width: 24px; text-align: center; color: #237b61; cursor: help; }
.lab-info::after { content: "ⓘ"; }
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
.item-picker-label[hidden] {
  display: none;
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
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 8px;
  overflow: hidden;
  text-overflow: ellipsis;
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
.item-picker-option[data-has-detail="true"] {
  min-height: 64px;
  align-items: flex-start;
}
.item-picker-option[data-has-detail="true"] > img,
.item-picker-option[data-has-detail="true"] > .item-picker-icon-placeholder {
  margin-top: 2px;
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
.item-picker-option-content {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 10px;
}
.item-picker-option-content[data-has-detail="true"] {
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
}
.item-picker-option-name {
  overflow-wrap: anywhere;
}
.item-picker-option-detail {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  color: #718078;
  font-size: 0.78rem;
  font-weight: 400;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.item-picker-category {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #3d5149;
  font-weight: 600;
  white-space: nowrap;
}
.item-picker-category-icon {
  width: 20px !important;
  height: 20px !important;
  flex: 0 0 20px !important;
}
.item-picker-detail-values {
  overflow-wrap: anywhere;
}
.item-picker-tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}
.item-picker-tag {
  padding: 1px 6px;
  border-radius: 999px;
  background: #eef3ef;
  color: #5d7066;
  font-size: 0.72rem;
  line-height: 1.45;
  white-space: nowrap;
}
.item-picker-tag-unknown {
  color: #87948c;
  font-size: 0.72rem;
}
.item-picker-value > .item-picker-option-name {
  overflow: hidden;
  flex: 0 1 auto;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.item-picker-modifier {
  font-size: 0.875em;
  font-weight: 600;
  white-space: nowrap;
}
.item-picker-modifier-up { color: #b86666; }
.item-picker-modifier-down { color: #6689ad; }
.item-picker-modifier-neutral { color: #87948c; }
.item-picker-option img,
.item-picker-value img,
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
  const { data, parentElement, setStateValue } = component;
  const root = parentElement.querySelector('.item-picker');
  if (!root) return;
  const optionImage = (option) =>
    option.image || data.imagesByKey?.[option.imageKey] || '';

  const label = root.querySelector('[data-label]');
  const trigger = root.querySelector('.item-picker-trigger');
  const value = root.querySelector('[data-value]');
  const menu = root.querySelector('[data-menu]');
  const search = root.querySelector('[data-search]');
  const optionsNode = root.querySelector('[data-options]');
  const wasOpen = !menu.hidden;
  const oldQuery = search.value;
  let selected = typeof data.value === 'string' ? data.value : '';

  label.textContent = data.label || '';
  label.hidden = Boolean(data.hideLabel);
  const selectedOption = (Array.isArray(data.options) ? data.options : [])
    .find((option) => option.label === selected);
  renderOptionContent(value, selectedOption || { label: selected }, true, false);
  trigger.disabled = Boolean(data.disabled);
  trigger.setAttribute(
    'aria-label',
    `${data.label || ''}: ${selected}${modifierDescription(selectedOption)}`
  );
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
      row.dataset.hasDetail = String(
        Boolean(option.detail || option.category || option.tags !== undefined)
      );

      const imageSource = optionImage(option);
      if (imageSource) {
        const image = document.createElement('img');
        image.src = imageSource;
        image.alt = '';
        image.width = 28;
        image.height = 28;
        image.loading = 'lazy';
        image.decoding = 'async';
        image.onerror = () => image.replaceWith(makePlaceholder());
        row.appendChild(image);
      } else if (data.reserveImageSpace !== false) {
        row.appendChild(makePlaceholder());
      }

      const content = document.createElement('span');
      content.className = 'item-picker-option-content';
      content.dataset.hasDetail = row.dataset.hasDetail;
      renderOptionContent(content, option);
      row.appendChild(content);
      row.addEventListener('mouseenter', () => {
        activeIndex = index;
        updateActiveRow();
      });
      row.addEventListener('click', () => {
        menu.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
        trigger.focus();
        if (option.label !== selected) {
          selected = option.label;
          renderOptionContent(value, option, true, false);
          trigger.setAttribute(
            'aria-label',
            `${data.label || ''}: ${selected}${modifierDescription(option)}`
          );
          setStateValue('selected', selected);
        }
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

  function renderOptionContent(container, option, showImage = false, showDetail = true) {
    container.replaceChildren();
    const imageSource = optionImage(option);
    if (showImage && imageSource) {
      const image = document.createElement('img');
      image.src = imageSource;
      image.alt = '';
      image.width = 28;
      image.height = 28;
      image.decoding = 'async';
      image.onerror = () => image.remove();
      container.appendChild(image);
    }

    const name = document.createElement('span');
    name.className = 'item-picker-option-name';
    name.textContent = String(option.label || '');
    if (option.tooltip) {
      name.dataset.labTip = option.tooltip;
      name.tipImage = imageSource;
      const info = document.createElement('span');
      info.className = 'lab-info';
      name.appendChild(info);
    }
    container.appendChild(name);

    if (showDetail && (option.category || option.detail || option.tags !== undefined)) {
      const detail = document.createElement('span');
      detail.className = 'item-picker-option-detail';
      if (option.category) {
        const category = document.createElement('span');
        category.className = 'item-picker-category';
        const categoryImage = data.imagesByKey?.[option.category.iconKey];
        if (categoryImage) {
          const icon = document.createElement('img');
          icon.className = 'item-picker-category-icon';
          icon.src = categoryImage;
          icon.alt = '';
          icon.width = 20;
          icon.height = 20;
          icon.decoding = 'async';
          category.appendChild(icon);
        }
        const categoryName = document.createElement('span');
        categoryName.textContent = String(option.category.label || '');
        category.appendChild(categoryName);
        detail.appendChild(category);
      }
      if (option.detail) {
        const values = document.createElement('span');
        values.className = 'item-picker-detail-values';
        values.textContent = String(option.detail);
        detail.appendChild(values);
      }
      container.appendChild(detail);
    }

    if (showDetail && Array.isArray(option.tags) && option.tags.length > 0) {
      const tagList = document.createElement('span');
      tagList.className = 'item-picker-tag-list';
      for (const tagText of option.tags) {
        const tag = document.createElement('span');
        tag.className = 'item-picker-tag';
        tag.textContent = String(tagText);
        tagList.appendChild(tag);
      }
      container.appendChild(tagList);
    } else if (showDetail && option.tags === null) {
      const unknownTags = document.createElement('span');
      unknownTags.className = 'item-picker-tag-unknown';
      unknownTags.textContent = 'タグ未確認';
      container.appendChild(unknownTags);
    }

    if (option.raisedStat && option.loweredStat) {
      appendModifier(container, `↑ ${option.raisedStat} ×1.1`, 'up');
      appendModifier(container, `↓ ${option.loweredStat} ×0.9`, 'down');
    } else if (option.neutral) {
      appendModifier(container, '補正なし', 'neutral');
    }
  }

  function appendModifier(container, text, direction) {
    const modifier = document.createElement('span');
    modifier.className = `item-picker-modifier item-picker-modifier-${direction}`;
    modifier.textContent = text;
    container.appendChild(modifier);
  }

  function modifierDescription(option) {
    if (!option) return '';
    if (option.raisedStat && option.loweredStat) {
      return `、上昇 ${option.raisedStat}、下降 ${option.loweredStat}`;
    }
    return option.neutral ? '、補正なし' : '';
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
    tooltip_kind: str | None = None,
    option_modifiers: dict[str, tuple[str, str]] | None = None,
    option_details: dict[str, str] | None = None,
    option_categories: dict[str, dict[str, str]] | None = None,
    option_tags: dict[str, list[str] | None] | None = None,
    neutral_options: Sequence[str] = (),
    reserve_image_space: bool = True,
    hide_label: bool = False,
) -> str:
    """Render a searchable selectbox-like control with optional images and modifiers."""
    option_modifiers = option_modifiers or {}
    option_details = option_details or {}
    option_categories = option_categories or {}
    option_tags = option_tags or {}
    neutral_option_names = set(neutral_options)
    images_by_key: dict[str, str] = {}
    image_keys: dict[str, str] = {}

    def register_image(image: str | None) -> str | None:
        if not image:
            return None
        image_key = image_keys.get(image)
        if image_key is None:
            image_key = f"image-{len(images_by_key)}"
            image_keys[image] = image_key
            images_by_key[image_key] = image
        return image_key

    component_options = []
    for option in options:
        category = option_categories.get(option)
        category_option = None
        if category:
            category_option = {
                "label": category.get("label", ""),
                "iconKey": register_image(category.get("image")),
            }
        component_option = {
            "label": option,
            "imageKey": register_image(image_sources.get(option)),
            "raisedStat": option_modifiers.get(option, (None, None))[0],
            "loweredStat": option_modifiers.get(option, (None, None))[1],
            "neutral": option in neutral_option_names,
            "detail": option_details.get(option),
            "category": category_option,
        }
        if tooltip_kind:
            component_option["tooltip"] = entity_content(tooltip_kind, option, include_icon=False)
        if option in option_tags:
            component_option["tags"] = option_tags[option]
        component_options.append(component_option)
    component_key = f"{key}_image_select"

    def sync_selected_value() -> None:
        component_state = st.session_state.get(component_key)
        if not isinstance(component_state, dict):
            return
        selected_value = component_state.get("selected")
        if isinstance(selected_value, str) and selected_value in options:
            st.session_state[key] = selected_value

    result = _get_component()(
        data={
            "label": label,
            "options": component_options,
            "imagesByKey": images_by_key,
            "value": value,
            "disabled": disabled,
            "reserveImageSpace": reserve_image_space,
            "hideLabel": hide_label,
        },
        default={"selected": value},
        key=component_key,
        width="stretch",
        height="content",
        on_selected_change=sync_selected_value,
    )
    selected = result.get("selected")
    return selected if isinstance(selected, str) and selected in options else value
