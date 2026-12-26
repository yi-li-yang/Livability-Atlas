import { cellToLatLng } from "h3-js";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type Bundle,
  fewHomes,
  loadBundle,
  neighbourhoodAt,
  OUT_OF_REACH,
} from "./data/bundle";
import { formatMeasured } from "./features/factors/evidence";
import { FactorTree } from "./features/factors/FactorTree";
import { type Layout, loadLayout, saveLayout } from "./features/factors/layout";
import { atStart } from "./features/factors/level";
import { ModeSwitch } from "./features/factors/ModeSwitch";
import { QuickLook } from "./features/factors/QuickLook";
import { WhyPanel } from "./features/factors/WhyPanel";
import { Guide } from "./features/guide/Guide";
import {
  GUIDE_STEPS,
  markGuideSeen,
  shouldShowGuide,
} from "./features/guide/steps";
import { KnownPlaces } from "./features/known-places/KnownPlaces";
import { knownPlaceRows } from "./features/known-places/known";
import { LimitsPanel } from "./features/limits/LimitsPanel";
import {
  canLimit,
  limitableIndicators,
  nothingListed,
  rangeOf,
} from "./features/limits/limits";
import { CELL_OPACITY } from "./features/map/colour";
import { HexMap, type Hover, WIDE_ZOOM } from "./features/map/HexMap";
import { cellColours, cellOutlines, toHexCells } from "./features/map/hexcells";
import { Legend } from "./features/map/Legend";
import {
  type ColourBy,
  fifthColours,
  loadColourBy,
  saveColourBy,
  scoreSpread,
} from "./features/map/rank";
import { useScheme } from "./features/map/theme";
import {
  legendEnds,
  noDataNote,
  viewedIndicator,
  viewOptions,
} from "./features/map/views";
import { neighbourhoodStabilitySteps } from "./features/neighbourhoods/stability";
import { TopNeighbourhoods } from "./features/neighbourhoods/TopNeighbourhoods";
import { topNeighbourhoods } from "./features/neighbourhoods/top";
import {
  PlacesPanel,
  type PostcodeResult,
} from "./features/places/PlacesPanel";
import {
  findPostcode,
  loadPlaces,
  type Place,
  type PostcodeTable,
  savePlaces,
  withoutPlace,
  withPlace,
} from "./features/places/places";
import { minutesToPlaces, withPlaces } from "./features/places/withPlaces";
import { PlannedNearby } from "./features/planned/PlannedNearby";
import {
  drawn,
  loadSites,
  oldRecordsNear,
  type PlannedSite,
} from "./features/planned/sites";
import { PresetPicker } from "./features/presets/PresetPicker";
import {
  fromPreset,
  matchingPreset,
  startEntries,
  undoPreset,
} from "./features/presets/presets";
import { reportUrl } from "./features/report/report";
import { NearestSchoolsList } from "./features/schools/NearestSchoolsList";
import {
  loadSchools,
  type NearestSchools,
  schoolsNear,
} from "./features/schools/schools";
import { SearchBox } from "./features/search/SearchBox";
import type { Found } from "./features/search/search";
import { CopyLink } from "./features/share/CopyLink";
import { decodeSeen, linkText } from "./features/share/link";
import { comparison } from "./features/shortlist/compare";
import { Shortlist } from "./features/shortlist/Shortlist";
import {
  loadShortlist,
  MAX_SHORTLIST,
  saveShortlist,
  toggled,
} from "./features/shortlist/storage";
import type { Manifest, ManifestFactor } from "./generated/manifest.schema";
import {
  encodeProfile,
  loadProfile,
  pruneProfile,
  saveProfile,
} from "./profile/storage";
import {
  explainCell,
  hasLine,
  rankableScores,
  rankOf,
  sortedScores,
} from "./scoring/explain";
import {
  allLeafScores,
  excludedCells,
  FAILED,
  findFactor,
  type Profile,
  scoreRegion,
  UNCHECKED,
  uncheckedCounts,
} from "./scoring/region";
import type { TravelData } from "./travel/estimate";
import { loadPostcodes, loadStations, loadTravel } from "./travel/load";
import { useIsPhone } from "./useIsPhone";

const BUNDLES_URL =
  import.meta.env.VITE_BUNDLES_URL ?? `${import.meta.env.BASE_URL}bundles`;
const REGION = "london";
/** One empty list, so that the map is not drawn again for a new one. */
const NO_SITES: readonly PlannedSite[] = [];

type State =
  | { status: "loading" }
  | { status: "ready"; bundle: Bundle }
  | { status: "failed" };

/** The browser's storage, or null where it is blocked, as in some private windows. */
function browserStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** The ids of every factor and measured indicator in a factor tree, and `indicator:option`. */
function idsIn(manifest: Manifest): Set<string> {
  const factors = manifest.factors;
  const ids = new Set<string>();
  const visit = (factor: ManifestFactor) => {
    ids.add(factor.id);
    if (factor.indicator) ids.add(factor.indicator);
    for (const child of factor.children ?? []) visit(child);
  };
  for (const factor of factors) visit(factor);
  for (const indicator of manifest.indicators) {
    for (const option of indicator.options ?? []) {
      ids.add(`${indicator.id}:${option.id}`);
    }
  }
  return ids;
}

export function App() {
  const [state, setState] = useState<State>({ status: "loading" });
  const [profile, setProfile] = useState<Profile>(() =>
    loadProfile(window.location.hash, browserStorage()),
  );
  // The hex cell and the map's view that the link opened with, read before the app rewrites the
  // link, and shown once the data has loaded.
  const [linked] = useState(() => decodeSeen(window.location.hash));
  const [layout, setLayout] = useState<Layout>(() =>
    loadLayout(browserStorage()),
  );
  const [hover, setHover] = useState<Hover | null>(null);
  // Colour by the score or by the rank in the region (D24): how the user likes to see the map, so
  // it is kept in the browser and not in the link, like the factor tree's layout.
  const [colourBy, setColourBy] = useState<ColourBy>(() =>
    loadColourBy(browserStorage()),
  );
  const mapArea = useRef<HTMLElement>(null);
  const [selected, setSelected] = useState<number | null>(null);
  // The profile before the user started from a preset, so that "Undo" can bring it back.
  const [beforePreset, setBeforePreset] = useState<Profile | null>(null);
  // The profile before "Start again", so that its "Undo" can bring it back; any change after
  // starting again forgets it.
  const [beforeReset, setBeforeReset] = useState<{
    profile: Profile;
    beforePreset: Profile | null;
  } | null>(null);
  useEffect(() => {
    if (!atStart(profile)) setBeforeReset(null);
  }, [profile]);
  const [opacity, setOpacity] = useState(CELL_OPACITY);
  // What the map shows in place of the livability score: a factor or a measured indicator.
  const [view, setView] = useState<string | null>(null);
  // On a phone the preferences are a sheet along the bottom, shut until the user opens it.
  const phone = useIsPhone();
  const scheme = useScheme();
  // It opens half-way, so that the map stays in view while a weight moves (the owner's choice,
  // 2026-11-25), and opens further on "Show more".
  const [sheet, setSheet] = useState<"shut" | "half" | "full">("shut");
  const sheetOpen = sheet !== "shut";
  const sheetBody = useRef<HTMLDivElement>(null);
  // On opening half-way, the sliders come to the top of the sheet, unless the user has already
  // scrolled it: the presets, the top neighbourhoods and the picture of the weights are above.
  useEffect(() => {
    const body = sheetBody.current;
    if (sheet !== "half" || !body || body.scrollTop > 0) return;
    const weights = body.querySelector<HTMLElement>("[data-weights]");
    if (weights) {
      body.scrollTop =
        weights.getBoundingClientRect().top - body.getBoundingClientRect().top;
    }
  }, [sheet]);
  // The short guide on the first visit: the step it is at, or null when it is not showing. It
  // starts once the map data has loaded, unless this browser has skipped or finished it.
  const [guideStep, setGuideStep] = useState<number | null>(null);
  const guideTarget =
    guideStep === null ? null : (GUIDE_STEPS[guideStep]?.target ?? null);
  // On a phone the guide opens the sheet to show the factors and "Start from", closing a cell's
  // reasons, which hide the sheet, and shuts it again to show the map.
  useEffect(() => {
    if (!phone || guideTarget === null) return;
    if (guideTarget === "factors" || guideTarget === "start-from") {
      setSelected(null);
      setSheet((now) => (now === "shut" ? "half" : now));
    } else if (guideTarget === "map") {
      setSheet("shut");
    }
  }, [phone, guideTarget]);
  // A step in the preferences scrolls its part into view once it shows: after the sheet has opened
  // and brought the sliders to its top (above), and after a cell's reasons have closed.
  const guideScroll = useRef(false);
  useEffect(() => {
    guideScroll.current =
      guideTarget === "factors" || guideTarget === "start-from";
  }, [guideTarget]);
  // biome-ignore lint/correctness/useExhaustiveDependencies: it tries again when the sheet opens or the reasons close.
  useEffect(() => {
    if (!guideScroll.current || !guideTarget) return;
    const target = document.querySelector(`[data-guide="${guideTarget}"]`);
    if (!target || target.getClientRects().length === 0) return;
    // Only the panel scrolls: the page itself must not move, or the header leaves the window.
    for (let panel = target.parentElement; panel; panel = panel.parentElement) {
      if (!["auto", "scroll"].includes(getComputedStyle(panel).overflowY)) {
        continue;
      }
      panel.scrollTop +=
        target.getBoundingClientRect().top - panel.getBoundingClientRect().top;
      break;
    }
    guideScroll.current = false;
  }, [guideTarget, sheet, selected]);
  const endGuide = () => {
    markGuideSeen(browserStorage());
    setGuideStep(null);
  };
  // The user's own places, kept in this browser only, and the travel files they need.
  const [places, setPlaces] = useState<Place[]>(() =>
    loadPlaces(browserStorage()),
  );
  const [picking, setPicking] = useState<string | null>(null);
  const [travel, setTravel] = useState<
    | { status: "idle" | "loading" | "failed" | "none" }
    | { status: "ready"; data: TravelData }
  >({ status: "idle" });
  const postcodes = useRef<Promise<PostcodeTable | null> | null>(null);
  // The sites where something is going to be built, where the bundle holds them: null until they
  // have loaded, and where it does not. The reasons always list them; the map draws them on request.
  const [sites, setSites] = useState<readonly PlannedSite[] | null>(null);
  const sitesDrawn = useMemo(() => drawn(sites ?? NO_SITES), [sites]);
  const [showSites, setShowSites] = useState(false);
  // The schools nearest to each hex cell, which load once a hex cell is open and schools count.
  const [schools, setSchools] = useState<NearestSchools | null>(null);
  const [focus, setFocus] = useState<{
    lng: number;
    lat: number;
    zoom?: number;
    request: number;
  } | null>(null);
  /** Takes the map to a point and opens the reasons of its hex cell, where it has one. */
  const goTo = (
    point: { lat: number; lng: number },
    cell: number | null,
    zoom?: number,
  ) => {
    setSelected(cell);
    setSheet("shut"); // so that the map shows where it went
    setFocus((now) => ({ ...point, zoom, request: (now?.request ?? 0) + 1 }));
  };

  useEffect(() => {
    loadBundle(BUNDLES_URL, REGION).then(
      (bundle) => setState({ status: "ready", bundle }),
      (error) => {
        console.error(error);
        setState({ status: "failed" });
      },
    );
  }, []);

  // The weights stay in this browser: in its storage, and in the link's fragment, which is never
  // sent to a server, so that a link carries them to a friend, with the hex cell whose reasons are
  // open and what the map shows. The choices (a faith, an ethnic group) are kept in the storage
  // only, so that a link does not say who sent it (D08).
  const loaded = state.status === "ready";
  useEffect(() => {
    // A link that opens a hex cell came to show that place: the guide would cover it (on a phone it
    // even closes it), so it waits for the next visit.
    if (loaded && linked.cell === null && shouldShowGuide(browserStorage())) {
      setGuideStep(0);
    }
  }, [loaded, linked]);
  useEffect(() => {
    if (!loaded) return;
    saveProfile(profile, browserStorage());
  }, [loaded, profile]);
  const openCell =
    state.status === "ready" && selected !== null
      ? (state.bundle.cells[selected] ?? null)
      : null;
  useEffect(() => {
    if (!loaded) return;
    const text = linkText(encodeProfile(profile), {
      cell: openCell,
      view,
    });
    const { pathname, search } = window.location;
    window.history.replaceState(
      null,
      "",
      text ? `#${text}` : `${pathname}${search}`,
    );
  }, [loaded, profile, openCell, view]);
  // A saved profile or link may name factors that this bundle does not have.
  useEffect(() => {
    if (state.status !== "ready") return;
    const known = idsIn(state.bundle.manifest);
    const limitable = limitableIndicators(state.bundle);
    setProfile((current) => {
      const pruned = pruneProfile(current, known, (limit) =>
        canLimit(limitable, limit),
      );
      return encodeProfile(pruned) === encodeProfile(current)
        ? current
        : pruned;
    });
  }, [state]);

  const flipped = profile.flipped;
  const choices = profile.choices;
  const ranges = profile.ranges;
  const base = state.status === "ready" ? state.bundle : null;
  useEffect(() => savePlaces(places, browserStorage()), [places]);
  // The shortlist, by hex cell id: in this browser only, never in the link (D08).
  const [shortlist, setShortlist] = useState<string[]>(() =>
    loadShortlist(browserStorage()),
  );
  useEffect(() => saveShortlist(shortlist, browserStorage()), [shortlist]);
  // A hex cell that the bundle does not have (one that a rebuild dropped) leaves the shortlist, so
  // that it neither hides in the comparison nor fills a place on it.
  const loadedBundle = state.status === "ready" ? state.bundle : null;
  useEffect(() => {
    if (!loadedBundle) return;
    const have = new Set(loadedBundle.cells);
    setShortlist((now) =>
      now.every((cell) => have.has(cell))
        ? now
        : now.filter((cell) => have.has(cell)),
    );
  }, [loadedBundle]);
  useEffect(() => {
    if (!loadedBundle?.manifest.planned_sites) return;
    let current = true;
    loadSites(loadedBundle).then(
      (found) => current && setSites(found),
      (error) => console.error(error),
    );
    return () => {
      current = false;
    };
  }, [loadedBundle]);
  // The travel files are large, so they load only once the user has a place.
  useEffect(() => {
    if (!base || places.length === 0 || travel.status !== "idle") return;
    if (!base.manifest.travel) {
      setTravel({ status: "none" });
      return;
    }
    setTravel({ status: "loading" });
    loadTravel(base).then(
      (data) =>
        setTravel(data ? { status: "ready", data } : { status: "none" }),
      (error) => {
        console.error(error);
        setTravel({ status: "failed" });
      },
    );
  }, [base, places.length, travel.status]);
  // After a failed load, a change to the places tries again.
  useEffect(() => {
    if (places.length > 0) {
      setTravel((now) => (now.status === "failed" ? { status: "idle" } : now));
    }
  }, [places]);
  const perPlace = useMemo(
    () =>
      travel.status === "ready" && places.length > 0
        ? minutesToPlaces(travel.data, places)
        : [],
    [travel, places],
  );
  // With places of their own, travel time is the time to them: the bundle the app scores says so.
  const bundle = useMemo(
    () => (base ? withPlaces(base, perPlace) : null),
    [base, perPlace],
  );
  const placesStatus =
    places.length === 0
      ? null
      : travel.status === "loading" || travel.status === "idle"
        ? "Working out travel times to your places…"
        : travel.status === "failed"
          ? "Travel times to your places could not be loaded."
          : travel.status === "none"
            ? "This map has no travel data for your places yet."
            : "Travel time on the map is now the time to your places.";
  /** The region's postcodes, loaded once, when the first is asked for: the table is large. */
  const postcodeTable = useCallback(async () => {
    if (!base) return null;
    postcodes.current ??= loadPostcodes(base);
    try {
      return await postcodes.current;
    } catch (error) {
      postcodes.current = null; // the next try loads the table again
      throw error;
    }
  }, [base]);
  const stationNames = useCallback(
    async () => (base ? loadStations(base) : []),
    [base],
  );
  const findPostcodePlace = async (
    name: string,
    text: string,
  ): Promise<PostcodeResult> => {
    if (!base) return "failed";
    let table: PostcodeTable | null;
    try {
      table = await postcodeTable();
    } catch (error) {
      console.error(error);
      return "failed";
    }
    const point = table ? findPostcode(table, text) : null;
    if (!point) return "not found";
    setPlaces((now) => withPlace(now, { name, ...point }));
    return "added";
  };
  const cells = useMemo(() => (bundle ? toHexCells(bundle) : []), [bundle]);
  // The lowest and highest value of each user-range indicator: the ends of its band's slider.
  const extents = useMemo(() => {
    const out: Record<string, { min: number; max: number }> = {};
    for (const indicator of bundle?.manifest.indicators ?? []) {
      if (indicator.preference_type !== "user-range" || !bundle) continue;
      const range = rangeOf(bundle.columns[indicator.column] ?? []);
      if (range) out[indicator.id] = range;
    }
    return out;
  }, [bundle]);
  // What a cell scores on each indicator depends on the data and the user's directions and bands, not on
  // the weights, so a change of weights only repeats the cheaper weighted sum below.
  const leaves = useMemo(
    () => (bundle ? allLeafScores(bundle, flipped, choices, ranges) : null),
    [bundle, flipped, choices, ranges],
  );
  const scores = useMemo(
    () => (bundle && leaves ? scoreRegion(bundle, profile, leaves) : null),
    [bundle, leaves, profile],
  );
  // The cells not known to meet every hard limit are greyed on the map and not ranked.
  const limits = profile.limits;
  const excluded = useMemo(
    () => (bundle ? excludedCells(bundle, limits ?? []) : null),
    [bundle, limits],
  );
  // The map shows the livability score, or one factor's own score, which the ranking and the top
  // neighbourhoods ignore: they answer where to live, and a view must not change the answer.
  const shown = useMemo(
    () =>
      bundle && leaves && view
        ? scoreRegion(bundle, profile, leaves, view)
        : scores,
    [bundle, leaves, profile, scores, view],
  );
  const viewChoices = useMemo(
    () => (bundle ? viewOptions(bundle.manifest) : []),
    [bundle],
  );
  // A link's hex cell opens its reasons, with the map moved to it, and its view shows on the map.
  // Either is left out where this bundle does not have it.
  const linkRead = useRef(false);
  useEffect(() => {
    if (linkRead.current || state.status !== "ready") return;
    linkRead.current = true;
    if (linked.view && viewChoices.some((o) => o.id === linked.view)) {
      setView(linked.view);
    }
    const index = linked.cell ? state.bundle.cells.indexOf(linked.cell) : -1;
    if (index >= 0) {
      const [lat, lng] = cellToLatLng(state.bundle.cells[index]);
      setSelected(index);
      setFocus((now) => ({ lng, lat, request: (now?.request ?? 0) + 1 }));
    }
  }, [state, linked, viewChoices]);
  const viewName = viewChoices.find((o) => o.id === view)?.name ?? null;
  const viewNode =
    bundle && view ? findFactor(bundle.manifest.factors, view) : undefined;
  const viewNote =
    viewName && shown?.every(Number.isNaN)
      ? noDataNote(viewName, viewNode, profile)
      : null;
  // A measured indicator shown alone: the legend's ends and the quick look give its values.
  const viewed =
    bundle && viewName ? viewedIndicator(bundle.manifest, view) : null;
  const ends = legendEnds(
    viewed,
    viewed !== null && (profile.flipped?.includes(viewed.id) ?? false),
  );
  // A cell with few or no homes, such as a park or an airport, is not a place to live (D22).
  const few = useMemo(() => (bundle ? fewHomes(bundle) : null), [bundle]);
  const countsHomes = bundle?.manifest.homes != null;
  const colours = useMemo(
    () =>
      shown
        ? (colourBy === "rank" ? fifthColours : cellColours)(
            shown,
            excluded ?? undefined,
            few ?? undefined,
          )
        : [],
    [shown, excluded, few, colourBy],
  );
  // With hard limits, how many hex cells that would count they leave out and why, for the legend's
  // keys, and how many each limit has no data to check, for the list of limits.
  const leftOut = useMemo(() => {
    if (!scores || !excluded || (limits ?? []).length === 0) return null;
    let failed = 0;
    let unchecked = 0;
    let of = 0;
    scores.forEach((score, i) => {
      if (Number.isNaN(score) || few?.[i]) return;
      of++;
      if (excluded[i] === FAILED) failed++;
      else if (excluded[i] === UNCHECKED) unchecked++;
    });
    return { failed, unchecked, of };
  }, [scores, excluded, few, limits]);
  const unchecked = useMemo(
    () =>
      bundle && scores
        ? uncheckedCounts(
            bundle,
            limits ?? [],
            (i) => !Number.isNaN(scores[i]) && !few?.[i],
          )
        : [],
    [bundle, scores, few, limits],
  );
  // A dot marks a cell left out only for want of data, so that it is not taken for one that fails.
  const dots = useMemo(
    () =>
      cells.flatMap((_, i) =>
        excluded?.[i] === UNCHECKED && !few?.[i] ? [i] : [],
      ),
    [cells, excluded, few],
  );
  const spread = useMemo(
    () =>
      shown
        ? scoreSpread(shown, excluded ?? undefined, few ?? undefined)
        : null,
    [shown, excluded, few],
  );
  // Hex cells with homes but no value for what the map shows, which the legend then names, so that
  // their grey is not taken for a place without homes.
  const withoutData = useMemo(
    () =>
      shown?.filter(
        (score, i) => Number.isNaN(score) && !few?.[i] && !excluded?.[i],
      ).length ?? 0,
    [shown, few, excluded],
  );
  const outOfReach = useMemo(
    () =>
      viewed !== null &&
      (bundle?.columns[viewed.column] ?? []).some((v) => v === OUT_OF_REACH),
    [bundle, viewed],
  );
  const outlines = useMemo(
    () => (few && countsHomes ? cellOutlines(few) : undefined),
    [few, countsHomes],
  );
  const ranked = useMemo(
    () =>
      scores && excluded
        ? sortedScores(rankableScores(scores, excluded))
        : null,
    [scores, excluded],
  );

  const top = useMemo(
    () =>
      bundle && scores && excluded
        ? topNeighbourhoods(bundle, scores, excluded, { count: 10 })
        : [],
    [bundle, scores, excluded],
  );

  // Places most people know, scored by the same preferences: never by a view, like the top.
  const known = useMemo(
    () =>
      bundle && scores && excluded && ranked
        ? knownPlaceRows(bundle, scores, ranked, excluded)
        : [],
    [bundle, scores, excluded, ranked],
  );

  const compared = useMemo(
    () =>
      bundle && scores && excluded && ranked
        ? comparison(bundle, profile, shortlist, scores, ranked, excluded)
        : null,
    [bundle, profile, shortlist, scores, ranked, excluded],
  );

  // The top neighbourhoods answer where to live by the livability score, so the map marks them
  // only while it shows that score, not a factor's own.
  const marks = useMemo(
    () =>
      viewName
        ? []
        : top.map((neighbourhood, i) => ({
            cell: neighbourhood.bestCell,
            place: i + 1,
          })),
    [viewName, top],
  );

  // How many of the top neighbourhoods stay when a weight moves by a fifth. It rescores the region
  // twice for each counted factor, so the list works it out only when it is opened, a step at a time.
  const stability = useCallback(
    () =>
      bundle && leaves && excluded
        ? neighbourhoodStabilitySteps(bundle, profile, { leaves, excluded })
        : null,
    [bundle, profile, leaves, excluded],
  );
  // A few essentials and everything (D14) come before the catalogue's presets.
  const presets = useMemo(
    () =>
      bundle
        ? [
            ...startEntries(bundle.manifest.factors),
            ...(bundle.manifest.presets ?? []),
          ]
        : [],
    [bundle],
  );
  const preset = useMemo(
    () =>
      bundle ? matchingPreset(profile, presets, bundle.manifest.factors) : null,
    [profile, bundle, presets],
  );

  /** What one cell scores and why, for the quick look and the panel of reasons. */
  const explained = (index: number | null) => {
    if (index === null || !bundle || !scores || !ranked) return null;
    const score = scores[index];
    const onMap = shown?.[index];
    const raw = viewed ? bundle.columns[viewed.column][index] : null;
    return {
      onMap:
        viewName && onMap !== undefined
          ? {
              name: viewName,
              score: Number.isNaN(onMap) ? null : onMap,
              value:
                viewed && raw !== null && !Number.isNaN(onMap)
                  ? formatMeasured(raw, viewed)
                  : null,
            }
          : null,
      explanation: explainCell(bundle, profile, index),
      rank:
        Number.isNaN(score) || excluded?.[index] ? null : rankOf(ranked, score),
      total: ranked.length,
    };
  };
  const hovered =
    hover && hover.index !== selected ? explained(hover.index) : null;
  const chosen = explained(selected);
  // The factors that hold a list of schools here, by phase: only the ones that the user counts.
  const schoolFactors = Object.entries(
    base?.manifest.schools?.factors ?? {},
  ).filter(([, id]) => chosen && hasLine(chosen.explanation.factors, id));
  const wantsSchools = schoolFactors.length > 0;
  useEffect(() => {
    if (!base || !wantsSchools || schools) return;
    let current = true;
    loadSchools(base).then(
      (found) => current && setSchools(found),
      (error) => console.error(error),
    );
    return () => {
      current = false;
    };
  }, [base, wantsSchools, schools]);
  const plannedFile = bundle?.manifest.planned_sites;
  const chosenCell = selected === null ? undefined : bundle?.cells[selected];
  let plannedNearby = null;
  if (sites && plannedFile && chosenCell && selected !== null) {
    const [lat, lng] = cellToLatLng(chosenCell);
    plannedNearby = (
      <PlannedNearby
        sites={sites}
        point={{ lat, lng }}
        radius={plannedFile.radius}
        asOf={plannedFile.as_of}
        old={oldRecordsNear(bundle, selected)}
      />
    );
  }

  const preferences =
    state.status === "ready" ? (
      <>
        <TopNeighbourhoods
          top={top}
          none={nothingListed(leftOut)}
          stability={stability}
          onChoose={(neighbourhood) => {
            const [lat, lng] = cellToLatLng(
              state.bundle.cells[neighbourhood.bestCell],
            );
            goTo({ lat, lng }, neighbourhood.bestCell);
          }}
        />
        <KnownPlaces
          rows={known}
          total={ranked?.length ?? 0}
          onChoose={(place) => {
            const [lat, lng] = cellToLatLng(state.bundle.cells[place.index]);
            goTo({ lat, lng }, place.index);
          }}
        />
        {compared && (
          <Shortlist
            table={compared}
            onChoose={(place) => {
              const [lat, lng] = cellToLatLng(place.cell);
              goTo({ lat, lng }, place.index);
            }}
            onRemove={(place) =>
              setShortlist((now) => now.filter((c) => c !== place.cell))
            }
          />
        )}
        <div data-guide="start-from">
          <PresetPicker
            presets={presets}
            current={preset}
            onChoose={(chosen) => {
              setBeforePreset((before) => (preset ? before : profile));
              setProfile(
                fromPreset(profile, chosen, state.bundle.manifest.factors),
              );
            }}
            onUndo={
              beforePreset
                ? () => {
                    setProfile(
                      undoPreset(
                        profile,
                        beforePreset,
                        state.bundle.manifest.factors,
                      ),
                    );
                    setBeforePreset(null);
                  }
                : undefined
            }
          />
        </div>
        <div data-guide="factors">
          <FactorTree
            factors={state.bundle.manifest.factors}
            indicators={state.bundle.manifest.indicators}
            extents={extents}
            profile={profile}
            layout={layout}
            heading={!phone}
            onChange={setProfile}
            onLayout={(next) => {
              setLayout(next);
              saveLayout(next, browserStorage());
            }}
            onReset={() => {
              setBeforeReset({ profile, beforePreset });
              setProfile({ weights: {} });
              setBeforePreset(null);
            }}
            onUndoReset={
              beforeReset
                ? () => {
                    setProfile(beforeReset.profile);
                    setBeforePreset(beforeReset.beforePreset);
                    setBeforeReset(null);
                  }
                : undefined
            }
          />
        </div>
        <div className="mt-4 border-t border-rule pt-3">
          <ModeSwitch
            mode={profile.mode ?? "mean"}
            onMode={(mode) =>
              setProfile(({ mode: _, ...rest }) =>
                mode === "balanced" ? { ...rest, mode } : rest,
              )
            }
          />
        </div>
        <div className="mt-4 border-t border-rule pt-3">
          <PlacesPanel
            places={places}
            picking={picking !== null}
            status={placesStatus}
            onFindPostcode={findPostcodePlace}
            onPick={setPicking}
            onRemove={(index) => setPlaces((now) => withoutPlace(now, index))}
          />
        </div>
        <div className="mt-4 border-t border-rule pt-3">
          <LimitsPanel
            bundle={bundle ?? state.bundle}
            profile={profile}
            unchecked={unchecked}
            onChange={setProfile}
          />
        </div>
      </>
    ) : null;

  const legend =
    state.status === "ready" ? (
      <Legend
        title={viewName ? `${viewName} score` : "Livability score"}
        low={ends?.low ?? "Worse"}
        high={ends?.high ?? "Better"}
        unit={ends?.unit}
        options={viewChoices}
        view={viewName ? view : null}
        note={viewNote}
        fewHomes={countsHomes}
        phone={phone}
        onView={setView}
        opacity={opacity}
        onOpacity={setOpacity}
        colourBy={colourBy}
        onColourBy={(next) => {
          setColourBy(next);
          saveColourBy(next, browserStorage());
        }}
        region={state.bundle.manifest.region.name}
        spread={spread}
        topMarked={!viewName && top.length > 0}
        leftOut={leftOut}
        withoutData={viewNote ? 0 : withoutData}
        outOfReach={outOfReach}
        planned={sites && { on: showSites, onToggle: setShowSites }}
      />
    ) : null;

  return (
    <div className="flex h-dvh flex-col">
      <header className="border-b border-rule px-4 py-2">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <h1 className="text-[20px] font-semibold leading-[1.15]">
            Livability Atlas
            {/* The project's mark: a square full stop in its accent (DESIGN.md). */}
            <span
              aria-hidden="true"
              className="ml-[0.1em] inline-block size-[0.22em] bg-[var(--accent)]"
            />
          </h1>
          {state.status === "ready" && (
            // On a phone held upright it takes a line of its own, under the name and the links.
            <div className="order-last w-full min-[560px]:order-none min-[560px]:ml-auto min-[560px]:w-52 md:w-72">
              <SearchBox
                bundle={state.bundle}
                loadTable={postcodeTable}
                loadNames={stationNames}
                onChoose={(found: Found) =>
                  goTo(
                    { lat: found.lat, lng: found.lng },
                    found.cell,
                    found.wide ? WIDE_ZOOM : undefined,
                  )
                }
              />
            </div>
          )}
          {state.status === "ready" && (
            <div className="flex items-center gap-4">
              <CopyLink />
              <button
                type="button"
                className="shrink-0 text-sm underline"
                onClick={() => setGuideStep(0)}
              >
                How it works
              </button>
            </div>
          )}
        </div>
        {state.status === "failed" && (
          <p role="alert" className="text-sm font-medium text-ink">
            The map data could not be loaded. Try again in a moment.
          </p>
        )}
      </header>
      <main ref={mapArea} data-guide="map" className="relative min-h-0 flex-1">
        <HexMap
          // The basemap is painted for one theme, so a new theme makes a new map.
          key={scheme}
          scheme={scheme}
          cells={cells}
          colours={colours}
          outlines={outlines}
          unchecked={dots}
          opacity={opacity}
          selected={selected}
          focus={focus}
          onHover={phone ? () => {} : setHover}
          places={places}
          marks={marks}
          sites={showSites ? sitesDrawn : NO_SITES}
          onSelect={(index) => {
            if (picking !== null && index !== null && bundle) {
              const [lat, lng] = cellToLatLng(bundle.cells[index]);
              setPlaces((now) => withPlace(now, { name: picking, lat, lng }));
              setPicking(null);
              return;
            }
            setSelected(index);
            // The reasons replace the quick look; it must not come back with an old cell after.
            setHover(null);
          }}
        />
        {state.status === "loading" && (
          <p
            role="status"
            className="absolute left-4 top-4 bg-raised px-3 py-1 text-sm shadow-float"
          >
            Loading the map data…
          </p>
        )}
        {state.status === "ready" &&
          (phone ? (
            <aside
              aria-label="Your preferences"
              data-covers-map
              className={`absolute inset-x-0 bottom-0 z-10 flex-col bg-raised shadow-float ${sheet === "full" ? "h-[66%] landscape:h-[50%]" : sheet === "half" ? "h-[42%] landscape:h-[40%]" : ""} ${chosen ? "hidden" : "flex"}`}
            >
              <div className="flex shrink-0 items-center">
                <button
                  type="button"
                  aria-expanded={sheetOpen}
                  className="flex h-12 min-w-0 flex-1 items-center gap-2 px-4 text-left font-medium"
                  onClick={() => setSheet(sheetOpen ? "shut" : "half")}
                >
                  What matters to you
                  <Chevron up={!sheetOpen} />
                </button>
                {sheetOpen && (
                  <button
                    type="button"
                    className="h-12 shrink-0 px-4 text-sm underline"
                    aria-label={
                      sheet === "full"
                        ? "Show less of the panel"
                        : "Show more of the panel"
                    }
                    onClick={() => setSheet(sheet === "full" ? "half" : "full")}
                  >
                    {sheet === "full" ? "Less" : "More"}
                  </button>
                )}
              </div>
              {/* Shut, not removed, so that what the user had opened inside is still there. */}
              <div
                ref={sheetBody}
                hidden={!sheetOpen}
                className="min-h-0 flex-1 overflow-y-auto p-3 pt-0"
              >
                {preferences}
              </div>
            </aside>
          ) : (
            // One column, so that the preferences give way as the legend grows and never lie under it.
            <div className="pointer-events-none absolute bottom-6 left-4 top-4 z-10 flex max-w-[calc(100%-2rem)] flex-col justify-between gap-2">
              <aside
                aria-label="Your preferences"
                data-covers-map
                className="pointer-events-auto relative min-h-0 w-80 max-w-full overflow-y-auto bg-raised p-3 shadow-float"
              >
                {preferences}
              </aside>
              {legend}
            </div>
          ))}
        {hover && hovered && !phone && (
          <div
            data-testid="quick-look"
            className="pointer-events-none absolute z-10 w-52 bg-raised p-3 shadow-float"
            style={{
              // The pointer is measured from the map's corner, so the card flips against the
              // map's own edges, not the window's.
              left:
                hover.x > (mapArea.current?.clientWidth ?? 0) - 230
                  ? hover.x - 220
                  : hover.x + 14,
              top:
                hover.y > (mapArea.current?.clientHeight ?? 0) - 170
                  ? hover.y - 150
                  : hover.y + 14,
            }}
          >
            <QuickLook {...hovered} />
          </div>
        )}
        {chosen && (
          <WhyPanel
            // A new cell opens as a new peek on a phone.
            key={selected ?? undefined}
            {...chosen}
            report={
              bundle && selected !== null
                ? reportUrl({
                    cell: bundle.cells[selected] ?? "",
                    neighbourhood: neighbourhoodAt(bundle, selected),
                    version: bundle.manifest.version,
                  })
                : undefined
            }
            places={
              selected !== null && perPlace.length === places.length
                ? places.map((place, i) => ({
                    name: place.name,
                    minutes: perPlace[i]?.[selected] ?? OUT_OF_REACH,
                  }))
                : []
            }
            shortlist={
              bundle && selected !== null && bundle.cells[selected]
                ? {
                    on: shortlist.includes(bundle.cells[selected]),
                    full: shortlist.length >= MAX_SHORTLIST,
                    onToggle: () =>
                      setShortlist((now) =>
                        toggled(now, bundle.cells[selected]),
                      ),
                  }
                : undefined
            }
            planned={plannedNearby}
            inside={
              schools && selected !== null
                ? Object.fromEntries(
                    schoolFactors.map(([phase, id]) => [
                      id,
                      <NearestSchoolsList
                        key={`${phase} ${selected}`}
                        phase={phase}
                        near={schoolsNear(schools, selected, phase)}
                      />,
                    ]),
                  )
                : undefined
            }
            phone={phone}
            onClose={() => setSelected(null)}
          />
        )}
        {phone && legend}
        {guideStep !== null && (
          <Guide
            step={guideStep}
            steps={GUIDE_STEPS}
            phone={phone}
            onNext={() =>
              setGuideStep((now) =>
                now === null ? null : Math.min(now + 1, GUIDE_STEPS.length - 1),
              )
            }
            onBack={() =>
              setGuideStep((now) =>
                now === null ? null : Math.max(now - 1, 0),
              )
            }
            onSkip={endGuide}
            onDone={endGuide}
          />
        )}
      </main>
      {state.status === "ready" && (
        <section
          aria-label="Data sources"
          className="px-4 py-1 text-xs text-muted"
        >
          <details>
            <summary className="cursor-pointer">About the data</summary>
            <p>
              Basemap: OpenFreeMap, © OpenMapTiles, with data from OpenStreetMap
              contributors.
            </p>
            <p>
              Privacy: your weights, limits, choices and places stay in your
              browser and are sent to no server; a postcode or a place you
              search for is looked up in tables the app loads, not sent
              anywhere. The map's tiles and labels come from OpenFreeMap, and
              its typefaces from Google Fonts.
            </p>
            {/* Datasets from one publisher often share a line of credit: show each line once. */}
            {[
              ...new Set(
                state.bundle.manifest.datasets.map((d) => d.attribution),
              ),
            ].map((credit) => (
              <p key={credit}>{credit}</p>
            ))}
          </details>
        </section>
      )}
    </div>
  );
}

/** The arrow on the handle of a phone's sheet: up to open it, down to shut it. */
function Chevron({ up }: { up: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 16 16"
      className="size-4 shrink-0 text-muted"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={up ? "M3.5 10 8 5.5l4.5 4.5" : "M3.5 6 8 10.5 12.5 6"} />
    </svg>
  );
}
