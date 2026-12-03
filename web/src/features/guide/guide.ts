import type { Store } from "../../profile/storage";

/**
 * The short guide on the first visit (docs/specs/2026-12-03-first-visit-guide.md): four steps,
 * each outlining one real part of the page.
 */

/** Where the browser keeps that the guide was skipped or finished. A new version shows it again. */
export const GUIDE_KEY = "atlas.guide.v1";

/** The part of the page a step outlines: the element with `data-guide="<target>"`. */
export type GuideTarget = "legend" | "factors" | "start-from" | "map";

export type GuideStep = { target: GuideTarget; title: string; body: string };

/** The steps, in order. The words are a draft for the owner to edit; the tests check only the order. */
export const GUIDE_STEPS: readonly GuideStep[] = [
  {
    target: "legend",
    title: "The map shows how well each area fits you.",
    body: "Blue-green fits best, red least. Areas left clear have few or no homes.",
  },
  {
    target: "factors",
    title: "Tell it what matters to you.",
    body: "Move a slider to say how much each thing matters, or count more factors from the list below.",
  },
  {
    target: "start-from",
    title: "Or start from a ready-made profile,",
    body: "such as a young family or a student.",
  },
  {
    target: "map",
    title: "Click an area to see why it scores what it does.",
    body: "Add the places you travel to often under Your places, and travel time counts them.",
  },
];

/** Whether to show the guide: not once it was skipped or finished, and always where storage is blocked. */
export function shouldShowGuide(store: Store | null): boolean {
  try {
    return store?.getItem(GUIDE_KEY) !== "seen";
  } catch {
    return true; // Storage is blocked, as in some private windows: the guide shows each visit.
  }
}

/** Notes in this browser that the guide was skipped or finished. Nothing is sent anywhere (D08). */
export function markGuideSeen(store: Store | null): void {
  try {
    store?.setItem(GUIDE_KEY, "seen");
  } catch {
    // Storage can be full or blocked: the guide then shows again on the next visit.
  }
}
