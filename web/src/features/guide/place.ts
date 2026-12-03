/** Where the guide draws its outline and puts its card, in the window's pixels. */

export type Box = { left: number; top: number; right: number; bottom: number };
export type Size = { width: number; height: number };

/** The space between the card and the window's edge, and between the card and its target. */
const MARGIN = 8;
const GAP = 12;
/** How far the outline sits outside its target. */
const RING = 4;

const clamp = (value: number, low: number, high: number) =>
  Math.max(low, Math.min(value, Math.max(low, high)));

/** The part two boxes share, or null when they share none. */
export function intersect(a: Box, b: Box): Box | null {
  const box = {
    left: Math.max(a.left, b.left),
    top: Math.max(a.top, b.top),
    right: Math.min(a.right, b.right),
    bottom: Math.min(a.bottom, b.bottom),
  };
  return box.right > box.left && box.bottom > box.top ? box : null;
}

/** The outline: a little outside the target, and inside the window. */
export function ringBox(target: Box, view: Size): Box {
  return {
    left: Math.max(1, target.left - RING),
    top: Math.max(1, target.top - RING),
    right: Math.min(view.width - 1, target.right + RING),
    bottom: Math.min(view.height - 1, target.bottom + RING),
  };
}

/**
 * Where the card's top left corner goes. On a desktop the card sits beside its target (to the right,
 * the left, below or above, the first with room), or inside a target too big to sit beside, such as
 * the map. On a phone it sits at the top of the map (`top`), clear of the sheet along the bottom, or
 * under a target at the top, such as the legend. Either way it stays inside the window.
 */
export function placeCard(
  target: Box | null,
  card: Size,
  view: Size,
  { phone, top = 0 }: { phone: boolean; top?: number },
): { left: number; top: number } {
  const maxLeft = view.width - card.width - MARGIN;
  const maxTop = view.height - card.height - MARGIN;
  const within = (left: number, y: number) => ({
    left: clamp(left, MARGIN, maxLeft),
    top: clamp(y, MARGIN, maxTop),
  });

  if (phone) {
    const y = top + MARGIN;
    const at = {
      left: MARGIN,
      top: y,
      right: MARGIN + card.width,
      bottom: y + card.height,
    };
    const small = target && target.bottom - target.top < view.height / 2;
    return target && small && intersect(at, target)
      ? within(MARGIN, target.bottom + GAP)
      : within(MARGIN, y);
  }

  if (!target) return within((view.width - card.width) / 2, MARGIN + 48);
  if (target.right + GAP + card.width <= view.width - MARGIN) {
    return within(target.right + GAP, target.top);
  }
  if (target.left - GAP - card.width >= MARGIN) {
    return within(target.left - GAP - card.width, target.top);
  }
  if (target.bottom + GAP + card.height <= view.height - MARGIN) {
    return within(target.left, target.bottom + GAP);
  }
  if (target.top - GAP - card.height >= MARGIN) {
    return within(target.left, target.top - GAP - card.height);
  }
  // Too big to sit beside: inside it, at the top right, where the map has the most room.
  return within(target.right - card.width - 2 * GAP, target.top + 2 * GAP);
}
