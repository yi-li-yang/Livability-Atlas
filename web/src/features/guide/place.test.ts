import { describe, expect, it } from "vitest";
import { type Box, intersect, placeCard, ringBox } from "./place";

const view = { width: 1280, height: 800 };
const card = { width: 288, height: 150 };

const inside = (at: { left: number; top: number }, size = card, v = view) =>
  at.left >= 0 &&
  at.top >= 0 &&
  at.left + size.width <= v.width &&
  at.top + size.height <= v.height;

const box = (
  left: number,
  top: number,
  width: number,
  height: number,
): Box => ({
  left,
  top,
  right: left + width,
  bottom: top + height,
});

describe("placeCard on a desktop", () => {
  it("puts the card to the right of a panel on the left, level with its top", () => {
    const at = placeCard(box(16, 60, 320, 300), card, view, { phone: false });
    expect(at.left).toBeGreaterThanOrEqual(336);
    expect(at.top).toBe(60);
  });

  it("keeps the card inside the window beside a panel at the bottom", () => {
    const at = placeCard(box(16, 600, 288, 180), card, view, { phone: false });
    expect(at.left).toBeGreaterThanOrEqual(304);
    expect(inside(at)).toBe(true);
  });

  it("puts the card to the left of a panel on the right", () => {
    const at = placeCard(box(900, 60, 360, 300), card, view, { phone: false });
    expect(at.left + card.width).toBeLessThanOrEqual(900);
    expect(inside(at)).toBe(true);
  });

  it("puts the card inside a target that fills the window, at its top right", () => {
    const at = placeCard(box(0, 45, 1280, 730), card, view, { phone: false });
    expect(at.left + card.width).toBeGreaterThan(1280 - 40);
    expect(at.top).toBeLessThan(100);
    expect(inside(at)).toBe(true);
  });

  it("keeps the card inside the window when there is no target", () => {
    expect(inside(placeCard(null, card, view, { phone: false }))).toBe(true);
  });

  it("keeps the card inside a small window", () => {
    const small = { width: 700, height: 500 };
    for (const target of [
      box(16, 60, 320, 300),
      box(16, 300, 288, 180),
      box(0, 45, 700, 430),
    ]) {
      const at = placeCard(target, card, small, { phone: false });
      expect(inside(at, card, small)).toBe(true);
    }
  });
});

describe("placeCard on a phone", () => {
  const phone = { width: 390, height: 664 };
  const wide = { width: 374, height: 150 };

  it("puts the card at the top of the map, clear of the sheet along the bottom", () => {
    const sheet = box(0, 380, 390, 260);
    const at = placeCard(sheet, wide, phone, { phone: true, top: 45 });
    expect(at.top).toBeGreaterThanOrEqual(45);
    expect(at.top + wide.height).toBeLessThanOrEqual(380);
  });

  it("puts the card under a target at the top, such as the legend", () => {
    const legend = box(8, 53, 374, 110);
    const at = placeCard(legend, wide, phone, { phone: true, top: 45 });
    expect(at.top).toBeGreaterThanOrEqual(163);
    expect(inside(at, wide, phone)).toBe(true);
  });

  it("puts the card at the top over a target that fills the map", () => {
    const map = box(0, 45, 390, 594);
    const at = placeCard(map, wide, phone, { phone: true, top: 45 });
    expect(at.top).toBeLessThan(80);
  });
});

describe("ringBox", () => {
  it("draws the ring a little outside the target", () => {
    expect(ringBox(box(16, 60, 320, 300), view)).toEqual(box(12, 56, 328, 308));
  });

  it("keeps the ring inside the window", () => {
    expect(ringBox(box(0, 45, 1280, 755), view)).toEqual(box(1, 41, 1278, 758));
  });
});

describe("intersect", () => {
  it("gives the part two boxes share, or null when they share none", () => {
    expect(intersect(box(0, 0, 100, 100), box(50, 50, 100, 100))).toEqual(
      box(50, 50, 50, 50),
    );
    expect(intersect(box(0, 0, 10, 10), box(20, 20, 10, 10))).toBeNull();
  });
});
