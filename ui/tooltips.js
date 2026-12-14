export default function () {
  const tip = document.createElement("div");
  tip.className = "lab-tip-popup";
  tip.id = "lab-tip-" + Math.random().toString(36).slice(2);
  tip.setAttribute("role", "tooltip");
  tip.setAttribute("popover", "manual");
  document.body.append(tip);
  let active, pinned, timer;
  function close() {
    clearTimeout(timer);
    active?.removeAttribute("aria-describedby");
    tip.hidePopover();
    active = pinned = null;
  }
  function position() {
    if (!active) return;
    if (!active.isConnected || !active.getClientRects().length) return close();
    const box = active.getBoundingClientRect();
    const x = Math.max(8, Math.min(box.left, innerWidth - tip.offsetWidth - 8));
    const y = box.bottom + tip.offsetHeight + 8 <= innerHeight ? box.bottom + 4 : box.top - tip.offsetHeight - 4;
    tip.style.left = x + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  function show(button) {
    clearTimeout(timer);
    if (button === active) return;
    close();
    active = button;
    if (button.dataset.labTip) {
      const title = document.createElement("strong");
      title.textContent = button.textContent;
      tip.innerHTML = button.dataset.labTip;
      tip.prepend(title);
      if (button.tipImage) {
        const icon = new Image(28, 28);
        icon.src = button.tipImage;
        icon.alt = "";
        title.before(icon);
      }
    } else {
      tip.replaceChildren(...Array.from(button.nextElementSibling.childNodes, n => n.cloneNode(true)));
    }
    button.setAttribute("aria-describedby", tip.id);
    tip.showPopover();
    position();
  }
  const buttonAt = e => e.composedPath().find(node =>
    node.matches?.(".lab-tip-trigger, [data-lab-tip]")
  );
  const listeners = new AbortController();
  function on(target, event, fn, capture = false) {
    target.addEventListener(event, fn, {capture, signal: listeners.signal});
  }
  on(document, "pointerover", e => {
    if (tip.contains(e.target)) clearTimeout(timer);
    const button = buttonAt(e);
    if (button && e.pointerType !== "touch") show(button);
  });
  on(document, "pointerout", e => {
    if (!pinned && (buttonAt(e) || tip.contains(e.target))) timer = setTimeout(close, 180);
  });
  on(document, "focusin", e => { const b = buttonAt(e); if (b) show(b); else close(); });
  on(document, "focusout", e => { if (buttonAt(e) && !pinned) close(); });
  on(document, "click", e => {
    const b = buttonAt(e);
    if (b?.dataset.labTip) {
      // Leave the label and arrow available for the normal picker action.
      if (!e.composedPath()[0].matches?.(".lab-info")) return close();
      e.stopPropagation();
    }
    if (b && pinned !== b) { show(b); pinned = b; }
    else if (!tip.contains(e.target)) close();
  }, true);
  on(document, "keydown", e => {
    if (active && e.key === "Escape") {
      e.stopPropagation();
      close();
    } else if (e.key === "F1") {
      const label = e.composedPath()[0].querySelector?.("[data-lab-tip]");
      if (label) {
        e.preventDefault();
        show(label);
      }
    }
  }, true);
  on(window, "resize", position);
  on(document, "scroll", position, true);
  const observer = new MutationObserver(() => { if (active && (!active.isConnected || !active.getClientRects().length)) close(); });
  observer.observe(document.body, {childList:true, subtree:true});
  return () => { listeners.abort(); observer.disconnect(); close(); tip.remove(); };
}
