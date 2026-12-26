import { PolygonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { MapLibreOverlay } from "@deck.gl/maplibre";
import { Map as MapLibreMap, setWorkerUrl } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef, useState } from "react";
import { type PlannedSite, siteRadius } from "../planned/sites";
import {
  EXCLUDED,
  FEW_HOMES_OUTLINE_MAX_PIXELS,
  FEW_HOMES_OUTLINE_METRES,
  type Rgba,
  UNCHECKED_DOT_METRES,
} from "./colour";
import type { HexCell } from "./hexcells";
import { type Inset, insetFor } from "./inset";
import { LONDON_BOUNDS, LONDON_CENTRE } from "./london";
import { DARK_BASEMAP_OWN, restack, type Stack } from "./stack";
import { basemapFor, type Scheme, token } from "./theme";

/** How close the map comes to a place it goes to. */
const FOCUS_ZOOM = 13;

/** How close it comes to an area as wide as a borough, so that most of it is in view. */
export const WIDE_ZOOM = 11.5;

// MapLibre 6 looks for its worker script beside the bundle, where Vite does not
// put it. Importing it with ?url makes Vite emit it, and this points MapLibre there.
setWorkerUrl(workerUrl);

// OpenFreeMap needs no key (docs/tech-stack.md). Positron is its light grey style, made to sit
// under data: its own colours stay out of the way of the cells'. stack.ts adds the land use, and in
// the dark theme repaints it in the stone of the dark ground.
const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";

const hex = ([r, g, b]: Rgba) =>
  `#${[r, g, b].map((c) => c.toString(16).padStart(2, "0")).join("")}`;

/** The prop `@deck.gl/maplibre` reads to put a layer under one of the basemap's (it declares no type for it). */
type InMap = { beforeId?: string };

/**
 * The part of the map that the panels over it leave clear: those marked `data-covers-map` beside
 * the map (the preferences, the legend, the reasons). The camera keeps what it is asked to show
 * inside it, with a small margin.
 */
function clearPart(element: HTMLElement | null): Inset {
  if (!element?.parentElement) return { top: 0, right: 0, bottom: 0, left: 0 };
  const panels = [
    ...element.parentElement.querySelectorAll("[data-covers-map]"),
  ].map((panel) => panel.getBoundingClientRect());
  const { top, right, bottom, left } = insetFor(
    element.getBoundingClientRect(),
    panels,
  );
  const margin = 8;
  return {
    top: top + margin,
    right: right + margin,
    bottom: bottom + margin,
    left: left + margin,
  };
}

/** The middle of a hexagon, as [longitude, latitude]. */
function centreOf(corners: readonly [number, number][]): [number, number] {
  const n = corners.length;
  return [
    corners.reduce((sum, [x]) => sum + x, 0) / n,
    corners.reduce((sum, [, y]) => sum + y, 0) / n,
  ];
}

/** Where the pointer is over a cell, in pixels from the map's top left corner. */
export interface Hover {
  index: number;
  x: number;
  y: number;
}

/**
 * Runs `add` while the map says its style is loaded. deck.gl adds its layers to the map only when
 * `isStyleLoaded()` is true, which MapLibre reports only once every tile has loaded too: on a slow
 * network the cells would wait for the whole basemap, and never come while the map keeps moving.
 * Adding a layer needs only the style itself, which has loaded by the time this is called.
 */
function withStyleLoaded(map: MapLibreMap, add: () => void): void {
  const own = map as unknown as { isStyleLoaded?: () => boolean };
  own.isStyleLoaded = () => true;
  try {
    add();
  } finally {
    delete own.isStyleLoaded;
  }
}

/**
 * A basemap of London with the hex cells drawn inside it, coloured by their score (D23): over the
 * land, under the water, roads and place names, which stay sharp. A cell with few or no homes has
 * no fill, so the land use under it shows. The user sets how solid the cells are.
 *
 * The cells are deck.gl layers interleaved with MapLibre's (`@deck.gl/maplibre`), handed over as
 * soon as the style has loaded (see `withStyleLoaded`).
 */
export function HexMap({
  cells,
  colours,
  outlines,
  unchecked,
  opacity,
  selected,
  focus,
  places = [],
  marks = [],
  sites = [],
  onHover,
  onSelect,
  scheme = "light",
}: {
  /** The page's theme. The map is made for one theme: give it a new key when the theme changes. */
  scheme?: Scheme;
  cells: HexCell[];
  /** The colour of each cell, in the order of `cells`. */
  colours: Rgba[];
  /** The colour of each cell's outline, such as that of a cell with few or no homes. */
  outlines?: Rgba[];
  /** The cells left out only because there is no data to check a hard limit, marked with a dot. */
  unchecked: readonly number[];
  /** How much of a cell's colour shows over the basemap, from 0 to 1. */
  opacity: number;
  /** The index of the cell the user has clicked, outlined on the map. */
  selected: number | null;
  /** Where to take the map: a new `request` number makes it fly there, as a repeated choice must. */
  focus: { lng: number; lat: number; zoom?: number; request: number } | null;
  /** The user's own places, marked on the map. */
  places?: readonly { name: string; lat: number; lng: number }[];
  /** The top neighbourhoods' best cells, marked on the map with their places in the list. */
  marks?: readonly { cell: number; place: number }[];
  /** The sites where something is going to be built, while the user has them on the map. */
  sites?: readonly PlannedSite[];
  onHover: (hover: Hover | null) => void;
  /** Called with the cell that was clicked, or null for a click on no cell. */
  onSelect: (index: number | null) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const overlay = useRef<MapLibreOverlay | null>(null);
  const [stack, setStack] = useState<Stack | null>(null);
  const map = useRef<MapLibreMap | null>(null);
  // The latest click handler, for the map's own click listener, which is added once.
  const select = useRef(onSelect);
  select.current = onSelect;
  const hover = useRef(onHover);
  hover.current = onHover;
  const fitted = useRef(false);

  useEffect(() => {
    if (!container.current) return;
    const basemap = new MapLibreMap({
      container: container.current,
      style: STYLE_URL,
      center: LONDON_CENTRE,
      zoom: 10,
      maxBounds: [
        [LONDON_BOUNDS[0] - 0.5, LONDON_BOUNDS[1] - 0.3],
        [LONDON_BOUNDS[2] + 0.5, LONDON_BOUNDS[3] + 0.3],
      ],
    });
    const layers = new MapLibreOverlay({ interleaved: true, layers: [] });
    basemap.addControl(layers);
    const colours = basemapFor(scheme);
    basemap.once("style.load", () =>
      setStack(
        restack(
          basemap,
          colours,
          scheme === "dark"
            ? {
                ...DARK_BASEMAP_OWN,
                ground: hex(token("ground")),
                boundary: hex(token("edge")),
                name: hex(token("muted")),
              }
            : undefined,
        ),
      ),
    );
    // A click is picked here, not by deck.gl's onClick: interleaved with MapLibre, deck.gl's own
    // click (picked asynchronously from the pointer-down) was lost on the full London bundle, while
    // hovering still worked. pickObject reads the cell under the point at once.
    basemap.on("click", (event) => {
      const picked = layers.pickObject({
        x: event.point.x,
        y: event.point.y,
        layerIds: ["hex-cells"],
      });
      select.current(picked && picked.index >= 0 ? picked.index : null);
    });
    // The quick look describes the cell under the pointer, so it goes when the pointer leaves the
    // map (onto a panel, the legend or off the page) and when the map starts to move under it.
    const element = container.current;
    const leave = () => hover.current(null);
    element.addEventListener("pointerleave", leave);
    basemap.on("movestart", leave);
    // Where the map came to rest, for the tests, which cannot see the canvas.
    const rest = () => {
      const { lng, lat } = basemap.getCenter();
      element.dataset.centre = `${lng.toFixed(4)},${lat.toFixed(4)}`;
      element.dataset.zoom = basemap.getZoom().toFixed(1);
    };
    basemap.on("moveend", rest);
    overlay.current = layers;
    map.current = basemap;
    return () => {
      element.removeEventListener("pointerleave", leave);
      overlay.current = null;
      map.current = null;
      basemap.remove();
    };
  }, [scheme]);

  // The first view: the region's centre in the middle of the part of the map the panels leave
  // clear, not under the panel. It waits for the cells, since the panels come with the data. A place
  // asked for before then, such as a hex cell in the link, is the first view instead: a jump made
  // after the flight would stop it short.
  useEffect(() => {
    const basemap = map.current;
    if (!basemap || !stack || cells.length === 0 || fitted.current) return;
    fitted.current = true;
    requestAnimationFrame(() =>
      basemap.jumpTo({
        center: focus ? [focus.lng, focus.lat] : LONDON_CENTRE,
        zoom: focus ? (focus.zoom ?? FOCUS_ZOOM) : basemap.getZoom(),
        padding: clearPart(container.current),
      }),
    );
  });

  useEffect(() => {
    if (focus && fitted.current) {
      map.current?.flyTo({
        center: [focus.lng, focus.lat],
        zoom: focus.zoom ?? FOCUS_ZOOM,
        duration: 900,
        padding: clearPart(container.current),
      });
    }
  }, [focus]);

  // A chosen cell stays in sight: if the reasons (or a sheet) open over it, the map moves it into
  // the clear part. It waits a frame, for the reasons to be drawn and measured.
  useEffect(() => {
    const basemap = map.current;
    if (!basemap || selected === null || !cells[selected]) return;
    const frame = requestAnimationFrame(() => {
      const [lng, lat] = centreOf(cells[selected].polygon);
      const point = basemap.project([lng, lat]);
      const clear = clearPart(container.current);
      const { clientWidth: width, clientHeight: height } =
        basemap.getContainer();
      const inside =
        point.x >= clear.left &&
        point.x <= width - clear.right &&
        point.y >= clear.top &&
        point.y <= height - clear.bottom;
      if (!inside) {
        basemap.easeTo({ center: [lng, lat], padding: clear, duration: 400 });
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [selected, cells]);

  useEffect(() => {
    const basemap = map.current;
    const deck = overlay.current;
    if (!stack || !basemap || !deck) return;
    // The colours that follow the theme: a cell left out, and the marks drawn over the cells, in
    // the visual system's ink and ground so that they read in either theme.
    const { excluded: leftOut, uncheckedDot } = basemapFor(scheme);
    const ink = token("ink");
    const ground = token("ground");
    withStyleLoaded(basemap, () =>
      deck.setProps({
        layers: [
          new PolygonLayer<HexCell, InMap>({
            id: "hex-cells",
            beforeId: stack.cellsBefore,
            data: cells,
            getPolygon: (cell) => cell.polygon,
            // Read by index, so that a new score only re-evaluates the colours, not the shapes.
            getFillColor: (_cell, { index }) =>
              colours[index] === EXCLUDED ? leftOut : colours[index],
            getLineColor: (_cell, { index }) =>
              outlines?.[index] ?? [0, 0, 0, 0],
            updateTriggers: { getFillColor: colours, getLineColor: outlines },
            filled: true,
            stroked: outlines !== undefined,
            lineWidthUnits: "meters",
            getLineWidth: FEW_HOMES_OUTLINE_METRES,
            lineWidthMaxPixels: FEW_HOMES_OUTLINE_MAX_PIXELS,
            opacity,
            pickable: true,
            autoHighlight: true,
            highlightColor: [255, 255, 255, 110],
            onHover: ({ index, x, y }) =>
              onHover(index >= 0 ? { index, x, y } : null),
          }),
          new ScatterplotLayer<number, InMap>({
            id: "unchecked-dots",
            beforeId: stack.cellsBefore,
            data: unchecked,
            getPosition: (index) => centreOf(cells[index].polygon),
            getRadius: UNCHECKED_DOT_METRES,
            radiusUnits: "meters",
            getFillColor: uncheckedDot,
            opacity,
          }),
          // What is going to be built, in ink and ground so that it reads on any score's colour: a
          // full disc is being built, a ring has permission, and a thin circle waits for a decision.
          new ScatterplotLayer<PlannedSite, InMap>({
            id: "planned-sites",
            beforeId: stack.labelsBefore,
            data: sites,
            getPosition: (site) => [site.lng, site.lat],
            getRadius: siteRadius,
            radiusUnits: "meters",
            radiusMinPixels: 2.5,
            radiusMaxPixels: 22,
            getFillColor: (site) =>
              site.stage === "building"
                ? ink
                : site.stage === "permission"
                  ? ground
                  : [0, 0, 0, 0],
            getLineColor: (site) => (site.stage === "building" ? ground : ink),
            lineWidthUnits: "pixels",
            getLineWidth: (site) => (site.stage === "permission" ? 2 : 1),
            stroked: true,
          }),
          new PolygonLayer<HexCell, InMap>({
            id: "selected-cell",
            beforeId: stack.labelsBefore,
            data: selected === null ? [] : [cells[selected]],
            getPolygon: (cell) => cell.polygon,
            filled: false,
            stroked: true,
            getLineColor: ink,
            lineWidthMinPixels: 3,
          }),
          new ScatterplotLayer<
            { name: string; lat: number; lng: number },
            InMap
          >({
            id: "your-places",
            beforeId: stack.labelsBefore,
            data: places,
            getPosition: (place) => [place.lng, place.lat],
            getRadius: 7,
            radiusUnits: "pixels",
            getFillColor: [255, 255, 255, 255],
            getLineColor: [20, 20, 20, 255],
            lineWidthMinPixels: 3,
            stroked: true,
          }),
          // The answer on the map: each top neighbourhood's best cell, with its place in the list.
          // These go over the place names, which would otherwise hide them in the centre.
          new ScatterplotLayer<{ cell: number; place: number }, InMap>({
            id: "top-marks",
            data: marks,
            getPosition: ({ cell }) => centreOf(cells[cell].polygon),
            getRadius: 9,
            radiusUnits: "pixels",
            getFillColor: ink,
            getLineColor: ground,
            lineWidthMinPixels: 2,
            stroked: true,
          }),
          new TextLayer<{ cell: number; place: number }, InMap>({
            id: "top-mark-numbers",
            data: marks,
            getPosition: ({ cell }) => centreOf(cells[cell].polygon),
            getText: ({ place }) => String(place),
            getSize: 11,
            sizeUnits: "pixels",
            getColor: ground,
            fontFamily: '"IBM Plex Mono", ui-monospace, monospace',
            fontWeight: 500,
            getTextAnchor: "middle",
            getAlignmentBaseline: "center",
            characterSet: "0123456789",
          }),
        ],
      }),
    );
  }, [
    stack,
    cells,
    colours,
    outlines,
    unchecked,
    opacity,
    selected,
    places,
    marks,
    sites,
    onHover,
    scheme,
  ]);

  return (
    <div
      ref={container}
      data-testid="map"
      data-cells={cells.length}
      data-sites={sites.length}
      className="h-full w-full"
    />
  );
}
