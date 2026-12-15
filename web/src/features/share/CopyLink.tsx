import { useEffect, useState } from "react";

/** How long the message under the button stays, in milliseconds. */
const SHOWN_FOR = 4000;

const SAID = {
  copied: "Link copied. Your places and choices are not in it.",
  refused: "Copy the address from the address bar.",
} as const;

/**
 * "Copy link": copies the page's address, which holds the profile, what the map shows and the open
 * hex cell (docs/specs/2026-12-15-share-link.md). Nothing is sent anywhere (D08). The message floats
 * under the button, so that it takes no room in the header, which a phone has little of.
 */
export function CopyLink() {
  const [said, setSaid] = useState<keyof typeof SAID | null>(null);
  // Each click starts the time again; a click while the message shows clears it for a frame, so
  // that a screen reader says it again.
  const [click, setClick] = useState(0);
  useEffect(() => {
    if (said === null || click === 0) return;
    const timer = window.setTimeout(() => setSaid(null), SHOWN_FOR);
    return () => window.clearTimeout(timer);
  }, [said, click]);
  const copy = async () => {
    setSaid(null);
    let next: keyof typeof SAID = "copied";
    try {
      await navigator.clipboard.writeText(window.location.href);
    } catch {
      next = "refused";
    }
    requestAnimationFrame(() => {
      setSaid(next);
      setClick((n) => n + 1);
    });
  };
  return (
    <span className="relative shrink-0 text-sm">
      <button
        type="button"
        className="underline"
        title="A link to this map: your weights, what the map shows and the hex cell you have open. Your places and choices stay in this browser."
        onClick={copy}
      >
        Copy link
      </button>
      <span
        role="status"
        className={
          said
            ? "absolute right-0 top-full z-30 mt-2 w-56 bg-raised p-2 text-xs shadow-float"
            : "sr-only"
        }
      >
        {said ? SAID[said] : ""}
      </span>
    </span>
  );
}
