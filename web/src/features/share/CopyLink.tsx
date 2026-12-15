import { useEffect, useState } from "react";

/** How long "Link copied" stays, in milliseconds. */
const SHOWN_FOR = 3000;

/**
 * "Copy link": copies the page's address, which holds the profile, what the map shows and the open
 * hex cell (docs/specs/2026-12-15-share-link.md). Nothing is sent anywhere (D08).
 */
export function CopyLink() {
  const [said, setSaid] = useState<"copied" | "refused" | null>(null);
  useEffect(() => {
    if (said !== "copied") return;
    const timer = window.setTimeout(() => setSaid(null), SHOWN_FOR);
    return () => window.clearTimeout(timer);
  }, [said]);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setSaid("copied");
    } catch {
      setSaid("refused");
    }
  };
  return (
    <span className="flex shrink-0 items-center gap-2 text-sm">
      <span role="status" className="text-muted">
        {said === "copied"
          ? "Link copied"
          : said === "refused"
            ? "Copy the address from the address bar"
            : ""}
      </span>
      <button
        type="button"
        className="underline"
        title="A link to this map: your weights, what the map shows and the hex cell you have open. Your places and choices stay in this browser."
        onClick={copy}
      >
        Copy link
      </button>
    </span>
  );
}
