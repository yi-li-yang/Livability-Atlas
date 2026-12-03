import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import type { GuideStep } from "./guide";
import { type Box, intersect, placeCard, ringBox } from "./place";

type Placed = { ring: Box | null; left: number; top: number };

const same = (a: Placed, b: Placed) =>
  a.left === b.left &&
  a.top === b.top &&
  a.ring?.left === b.ring?.left &&
  a.ring?.top === b.ring?.top &&
  a.ring?.right === b.ring?.right &&
  a.ring?.bottom === b.ring?.bottom;

/**
 * The part of an element that can be seen: its box, cut by every ancestor that scrolls or clips it
 * (the preferences panel, the phone's sheet) and by the window. Null when none of it shows.
 */
function visibleBox(element: Element): Box | null {
  const rect = element.getBoundingClientRect();
  let box: Box | null = {
    left: rect.left,
    top: rect.top,
    right: rect.right,
    bottom: rect.bottom,
  };
  for (
    let parent = element.parentElement;
    parent && box;
    parent = parent.parentElement
  ) {
    const style = getComputedStyle(parent);
    if (style.overflowX === "visible" && style.overflowY === "visible")
      continue;
    const clip = parent.getBoundingClientRect();
    box = intersect(box, clip);
  }
  return box
    ? intersect(box, {
        left: 0,
        top: 0,
        right: window.innerWidth,
        bottom: window.innerHeight,
      })
    : null;
}

/**
 * One step of the short guide on the first visit: an outline in the accent around a real part of
 * the page (the element with `data-guide="<target>"`), and a card beside it that says what it is.
 * The page is not dimmed and still works; the card is a dialog that does not trap the focus.
 */
export function Guide({
  step,
  steps,
  phone,
  onNext,
  onBack,
  onSkip,
  onDone,
}: {
  step: number;
  steps: readonly GuideStep[];
  phone: boolean;
  onNext(): void;
  onBack(): void;
  onSkip(): void;
  onDone(): void;
}) {
  const current = steps[step];
  const target = current?.target;
  const card = useRef<HTMLDivElement>(null);
  const heading = useId();
  const [placed, setPlaced] = useState<Placed>({
    ring: null,
    left: 8,
    top: 8,
  });

  // The target moves when the window is resized or turned, a panel scrolls, or the phone's sheet
  // opens, so the outline and the card follow it each frame while the guide shows. Nothing moves
  // in between: a user who prefers reduced motion sees no movement.
  useLayoutEffect(() => {
    if (!target) return;
    const measure = () => {
      const element = document.querySelector(`[data-guide="${target}"]`);
      const box = element ? visibleBox(element) : null;
      const view = { width: window.innerWidth, height: window.innerHeight };
      const size = {
        width: card.current?.offsetWidth ?? 288,
        height: card.current?.offsetHeight ?? 160,
      };
      const map = document
        .querySelector('[data-guide="map"]')
        ?.getBoundingClientRect();
      const next = {
        ring: box ? ringBox(box, view) : null,
        ...placeCard(box, size, view, { phone, top: map?.top ?? 0 }),
      };
      setPlaced((now) => (same(now, next) ? now : next));
    };
    measure();
    let frame = requestAnimationFrame(function follow() {
      measure();
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, [target, phone]);

  // Focus goes to the card at each step, and back to where it was when the guide ends.
  useEffect(() => {
    const before =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    return () => {
      if (before?.isConnected) before.focus();
    };
  }, []);
  useEffect(() => {
    if (step >= 0) card.current?.focus();
  }, [step]);

  if (!current) return null;
  const last = step === steps.length - 1;
  return (
    <>
      {placed.ring && (
        <div
          aria-hidden="true"
          data-testid="guide-outline"
          className="pointer-events-none fixed z-30 border-2 border-[var(--accent)]"
          style={{
            left: placed.ring.left,
            top: placed.ring.top,
            width: placed.ring.right - placed.ring.left,
            height: placed.ring.bottom - placed.ring.top,
          }}
        />
      )}
      <div
        ref={card}
        role="dialog"
        aria-labelledby={heading}
        tabIndex={-1}
        data-testid="guide"
        className={`fixed z-40 bg-raised p-3 text-sm shadow-float outline-none ${phone ? "w-[calc(100vw-1rem)]" : "w-72"}`}
        style={{ left: placed.left, top: placed.top }}
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          // Esc ends the guide only: an open cell's reasons stay open.
          event.stopPropagation();
          onSkip();
        }}
      >
        <p className="group-label">
          <span className="font-mono">{step + 1}</span> of{" "}
          <span className="font-mono">{steps.length}</span>
        </p>
        <h2 id={heading} className="mt-1 text-base font-semibold">
          {current.title}
        </h2>
        <p className="mt-1">{current.body}</p>
        <div className="mt-3 flex items-center gap-4">
          <button type="button" className="mr-auto underline" onClick={onSkip}>
            Skip
          </button>
          {step > 0 && (
            <button type="button" className="underline" onClick={onBack}>
              Back
            </button>
          )}
          <button
            type="button"
            className="font-medium underline"
            onClick={last ? onDone : onNext}
          >
            {last ? "Done" : "Next"}
          </button>
        </div>
      </div>
    </>
  );
}
