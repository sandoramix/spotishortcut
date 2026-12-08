// Popups that must escape clipping/transformed parents: move the node to
// <body> and place it next to an anchor, kept inside the window.
export function portal(node: HTMLElement) {
  document.body.appendChild(node);
  return { destroy: () => node.remove() };
}

/** Fixed-position style for a popup of `width` px below (or above) `anchor`, right-aligned. */
export function placeNear(anchor: HTMLElement | undefined, width: number, above = false): string {
  if (!anchor) return "";
  const r = anchor.getBoundingClientRect();
  const left = Math.max(4, Math.min(r.right - width, window.innerWidth - width - 4));
  const vertical = above ? `bottom:${window.innerHeight - r.top + 4}px;max-height:${r.top - 8}px`
    : `top:${r.bottom + 2}px;max-height:${window.innerHeight - r.bottom - 8}px`;
  return `left:${left}px;width:${width}px;${vertical}`;
}
