import streamlit as st


_JS = """
export default function ({ parentElement }) {
  const carousel = parentElement.closest(".st-key-chat_build_carousel");
  if (!carousel) return;

  const trigger = document.createElement("button");
  trigger.className = "chat-card-panel-trigger";
  trigger.type = "button";
  trigger.textContent = "ポケモンカードを見る";
  trigger.setAttribute("aria-haspopup", "dialog");
  trigger.hidden = true;

  const dialog = document.createElement("dialog");
  dialog.className = "chat-card-panel";
  dialog.setAttribute("aria-label", "ポケモンカード");
  const close = document.createElement("button");
  close.className = "chat-card-panel-close";
  close.type = "button";
  close.textContent = "閉じる";
  const content = document.createElement("div");
  content.className = "chat-card-panel-content";
  const panel = document.createElement("div");
  panel.className = "chat-card-panel-surface";
  const header = document.createElement("div");
  header.className = "chat-card-panel-header";
  header.append(close);
  panel.append(header, content);
  dialog.append(panel);
  document.body.append(trigger, dialog);

  let card = null;
  let composer = null;
  function sizePanel() {
    if (composer) dialog.style.height = Math.max(0, composer.getBoundingClientRect().top) + "px";
  }
  const composerSize = new ResizeObserver(sizePanel);
  window.addEventListener("resize", sizePanel);
  let cardVisible = true;
  const observer = new IntersectionObserver(([entry]) => {
    if (entry.target !== card) return;
    cardVisible = entry.isIntersecting;
    trigger.hidden = cardVisible;
  });

  function sync() {
    const bottom = document.querySelector('[data-testid="stBottom"]:has(.st-key-chat_prompt)');
    if (bottom !== composer) {
      composerSize.disconnect();
      composer = bottom;
      if (composer) composerSize.observe(composer);
      else dialog.style.removeProperty("height");
      sizePanel();
    }
    const currentCard = carousel.querySelector(".chat-build-card");
    if (currentCard === card) return;
    if (card) observer.unobserve(card);
    card = currentCard;
    cardVisible = true;
    trigger.hidden = true;
    if (card) observer.observe(card);
  }

  trigger.addEventListener("click", () => {
    if (!card || cardVisible || dialog.open) return;
    content.replaceChildren(card.cloneNode(true));
    sizePanel();
    dialog.show();
    panel.scrollTop = 0;
  });
  close.addEventListener("click", () => dialog.close());
  let backdropPressed = false;
  dialog.addEventListener("pointerdown", (event) => {
    backdropPressed = event.target === dialog;
  });
  dialog.addEventListener("pointercancel", () => { backdropPressed = false; });
  dialog.addEventListener("pointerup", (event) => {
    if (backdropPressed && event.target === dialog) dialog.close();
    backdropPressed = false;
  });
  function handleEscape(event) {
    if (dialog.open && event.key === "Escape" && !event.isComposing) dialog.close();
  }
  document.addEventListener("keydown", handleEscape);
  dialog.addEventListener("close", () => {
    backdropPressed = false;
    content.replaceChildren();
    if (!trigger.hidden && trigger.isConnected) trigger.focus({ preventScroll: true });
  });

  const layout = new MutationObserver(sync);
  layout.observe(document.body, { childList: true, subtree: true });
  sync();
  return () => {
    layout.disconnect();
    composerSize.disconnect();
    window.removeEventListener("resize", sizePanel);
    document.removeEventListener("keydown", handleEscape);
    observer.disconnect();
    dialog.remove();
    trigger.remove();
  };
}
"""


@st.cache_resource(show_spinner=False)
def _component():
    return st.components.v2.component(
        "chat_card_panel_with_composer", html="<span hidden></span>", js=_JS, isolate_styles=False
    )


def mount_chat_card_panel() -> None:
    _component()(key="chat_card_panel")
