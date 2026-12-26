import { useEffect, useId, useMemo, useState } from "react";
import type { Bundle } from "../../data/bundle";
import type { NamedStation } from "../../travel/load";
import type { PostcodeTable } from "../places/places";
import {
  type Found,
  findPlaces,
  findPostcodes,
  isWholePostcode,
  looksLikePostcode,
  placeIndex,
  stationIndex,
} from "./search";

/** Fewer letters than this say that nothing matches too soon. */
const ENOUGH = 3;

/**
 * "Find a postcode or a place": a field with a list of what matches under it, which takes the map
 * there. The words are looked up in this browser, never sent; the postcodes load once the text
 * starts as one does.
 */
export function SearchBox({
  bundle,
  loadTable,
  loadNames,
  onChoose,
}: {
  bundle: Bundle;
  /** Loads the region's postcodes, or null where the bundle has none. */
  loadTable: () => Promise<PostcodeTable | null>;
  /** Loads the stations' names, a small file, when the field is first used. */
  loadNames: () => Promise<NamedStation[]>;
  onChoose: (found: Found) => void;
}) {
  const listId = useId();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [table, setTable] = useState<
    | { status: "idle" | "loading" | "failed" }
    | { status: "ready"; data: PostcodeTable | null }
  >({ status: "idle" });
  const region = bundle.manifest.region.name;
  const [stations, setStations] = useState<readonly NamedStation[]>([]);
  const places = useMemo(() => placeIndex(bundle), [bundle]);
  const index = useMemo(
    () => [...places, ...stationIndex(bundle, stations)],
    [places, bundle, stations],
  );
  const [used, setUsed] = useState(false);
  useEffect(() => {
    if (!used) return;
    let current = true;
    // Without them the search still finds the places and the postcodes.
    loadNames().then(
      (found) => current && setStations(found),
      (error) => console.error(error),
    );
    return () => {
      current = false;
    };
  }, [used, loadNames]);
  const postcode = looksLikePostcode(text);

  useEffect(() => {
    if (!postcode || table.status !== "idle") return;
    setTable({ status: "loading" });
    loadTable().then(
      (data) => setTable({ status: "ready", data }),
      (error) => {
        console.error(error);
        setTable({ status: "failed" });
      },
    );
  }, [postcode, table.status, loadTable]);

  const results = useMemo(() => {
    if (text.trim().length < 2) return [];
    if (!looksLikePostcode(text)) return findPlaces(index, text);
    return table.status === "ready" && table.data
      ? findPostcodes(bundle, table.data, text)
      : [];
  }, [text, index, bundle, table]);

  let note: string | null = null;
  if (results.length === 0) {
    if (postcode && table.status === "failed") {
      note = "The postcodes could not be loaded. Try again.";
    } else if (postcode && table.status !== "ready") {
      note = "Looking up the postcode…";
    } else if (isWholePostcode(text)) {
      note = `That postcode is not in ${region}.`;
    } else if (text.trim().length >= ENOUGH) {
      note = `Nothing in ${region} matches “${text.trim()}”. Try an area near it, or a postcode.`;
    }
  }
  const showing = open && results.length > 0;

  const choose = (found: Found) => {
    setText(found.name);
    setOpen(false);
    onChoose(found);
  };

  return (
    <search
      className="relative block"
      // It shuts when the focus leaves it, not when it moves onto the list.
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <input
        type="search"
        role="combobox"
        aria-label="Find a postcode or a place"
        aria-expanded={showing}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showing ? `${listId}-${active}` : undefined}
        placeholder="Find a postcode or a place"
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        enterKeyHint="search"
        // 16 px on a phone: under that, iOS zooms the page into the field.
        className="block h-9 w-full border border-edge px-2 text-base min-[560px]:h-7 md:h-8 md:text-sm"
        value={text}
        onFocus={(event) => {
          event.currentTarget.select();
          setUsed(true);
          setOpen(true);
        }}
        onChange={(event) => {
          setText(event.target.value);
          setActive(0);
          setOpen(true);
          // After a failed load, more typing tries again.
          if (table.status === "failed") setTable({ status: "idle" });
        }}
        onKeyDown={(event) => {
          if (event.nativeEvent.isComposing) return;
          if (event.key === "Escape") {
            // The first shuts the list and keeps the words; the browser's own clears them after.
            if (showing) event.preventDefault();
            setOpen(false);
          } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            if (results.length === 0) return;
            event.preventDefault();
            setOpen(true);
            if (!showing) return;
            const step = event.key === "ArrowDown" ? 1 : -1;
            setActive((now) => (now + step + results.length) % results.length);
          } else if (event.key === "Enter") {
            const found = results[active];
            if (!found) return;
            event.preventDefault();
            choose(found);
            event.currentTarget.blur(); // a phone's keyboard would cover the map
          }
        }}
      />
      {showing && (
        <div
          id={listId}
          role="listbox"
          aria-label="Matches"
          className="absolute inset-x-0 top-full z-30 mt-1 max-h-[50dvh] overflow-y-auto bg-raised py-1 text-sm shadow-float"
        >
          {results.map((found, i) => (
            // biome-ignore lint/a11y/useKeyWithClickEvents: the field takes the keys, as a combobox does.
            <div
              key={found.id}
              id={`${listId}-${i}`}
              role="option"
              tabIndex={-1}
              aria-selected={i === active}
              className={`flex cursor-pointer items-baseline justify-between gap-3 px-2 py-2 md:py-1 ${i === active ? "bg-ground" : ""}`}
              onPointerMove={() => setActive(i)}
              onClick={() => choose(found)}
            >
              <span>{found.name}</span>
              <span className="text-right text-xs text-muted">
                {found.detail}
              </span>
            </div>
          ))}
        </div>
      )}
      <p
        role="status"
        className={
          open && note
            ? "absolute inset-x-0 top-full z-30 mt-1 bg-raised px-2 py-2 text-sm shadow-float"
            : "sr-only"
        }
      >
        {open ? note : null}
      </p>
    </search>
  );
}
