import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button, Popover } from "../../components/common";
import { MapMinimap, MapStage } from "../../components/map";
import type { ExceptionStep } from "../../lib/exceptions";
import type { Lens, VolumeLine } from "../../lib/lens";
import type { Graph, Layout } from "../../lib/mapTypes";
import {
  FRAME_SHARE,
  centreOn,
  findSteps,
  fitWidth,
  foldedPhaseOf,
  inView,
  percent,
  wholeMap,
  zoomStep,
  type Frame,
  type ZoomMode,
} from "../../lib/mapView";
import type { AsView } from "../../lib/views";

const ZOOMS: readonly { mode: ZoomMode; label: string }[] = [
  { mode: "fit", label: "Fit width" },
  { mode: "whole", label: "Whole map" },
  { mode: "full", label: "100%" },
];

export interface MapViewerProps {
  graph: Graph;
  layout: Layout;
  lens: Lens;
  view: AsView;
  selectedId: string | null;
  onSelect: (elementId: string) => void;
  withImages?: ReadonlySet<string> | undefined;
  routes?: ReadonlyMap<string, ExceptionStep> | undefined;
  volume?: ReadonlyMap<string, VolumeLine> | undefined;
  /** The phases drawn folded (the backend folds them; this only says which). */
  folded: readonly string[];
  onFolded: (phaseIds: string[]) => void;
  /** Placing a step listed under "To place" in a lane; omitted where the version can't change. */
  onPlace?: ((elementId: string, roleId: string) => void) | undefined;
  placing?: boolean;
  placeError?: string | null;
}

/**
 * The map in a frame that scrolls both ways, with zoom, a minimap, folding and focusing phases,
 * finding a step, and the steps still to place in a lane (R0, DECISIONS 117). Everything drawn is
 * the backend's layout; this decides only the scale and which part is in view.
 */
export function MapViewer({
  graph,
  layout,
  lens,
  view,
  selectedId,
  onSelect,
  withImages,
  routes,
  volume,
  folded,
  onFolded,
  onPlace,
  placing = false,
  placeError = null,
}: MapViewerProps) {
  const [mode, setMode] = useState<ZoomMode>("fit");
  const [custom, setCustom] = useState(1);
  const [frame, setFrame] = useState<Frame>({ left: 0, top: 0, width: 0, height: 0 });
  const [windowHeight, setWindowHeight] = useState(() => (typeof window === "undefined" ? 800 : window.innerHeight));
  const box = useRef<HTMLDivElement | null>(null);
  const observer = useRef<ResizeObserver | null>(null);

  const measure = useCallback((element: HTMLDivElement | null) => {
    observer.current?.disconnect();
    observer.current = null;
    box.current = element;
    if (!element) return;
    const read = () =>
      setFrame((f) => ({ ...f, width: element.clientWidth, height: element.clientHeight }));
    read();
    if (typeof ResizeObserver === "undefined") return;
    observer.current = new ResizeObserver(read);
    observer.current.observe(element);
  }, []);

  useEffect(() => {
    const onResize = () => setWindowHeight(window.innerHeight);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const scale =
    mode === "fit"
      ? fitWidth(frame.width, layout.canvas.w)
      : mode === "whole"
        ? wholeMap(frame.width, windowHeight * FRAME_SHARE, layout.canvas)
        : mode === "full"
          ? 1
          : custom;

  const scrollTo = useCallback((left: number, top: number) => {
    const element = box.current;
    if (!element) return;
    element.scrollLeft = left;
    element.scrollTop = top;
    setFrame((f) => ({ ...f, left, top }));
  }, []);

  // Keep the selected step in view: scroll only when it is not wholly visible.
  useEffect(() => {
    const node = layout.nodes.find((n) => n.id === selectedId);
    if (!node || frame.width === 0 || inView(node, scale, frame)) return;
    const target = centreOn(node.x + node.w / 2, node.y + node.h / 2, scale, frame);
    scrollTo(target.left, target.top);
    // Only a new selection, scale or drawing moves the map; scrolling by hand doesn't.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, scale, layout]);

  function zoom(direction: -1 | 1) {
    setCustom(zoomStep(scale, direction));
    setMode("custom");
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      zoom(1);
    } else if (event.key === "-" || event.key === "_") {
      event.preventDefault();
      zoom(-1);
    }
  }

  const scaled = { w: layout.canvas.w * scale, h: layout.canvas.h * scale };
  const larger = scaled.w > frame.width + 1 || scaled.h > frame.height + 1;
  const unplaced = layout.unplaced ?? [];

  return (
    <div className="map-viewer">
      <div className="map-nav">
        <div className="map-nav__group" role="group" aria-label="Zoom">
          {ZOOMS.map((z) => (
            <Button key={z.mode} aria-pressed={mode === z.mode} onClick={() => setMode(z.mode)}>
              {z.label}
            </Button>
          ))}
          <Button aria-label="Zoom out" onClick={() => zoom(-1)}>
            −
          </Button>
          <span className="map-nav__percent mono" aria-live="polite">
            {percent(scale)}
          </span>
          <Button aria-label="Zoom in" onClick={() => zoom(1)}>
            +
          </Button>
        </div>
        {graph.phases.length > 1 && <PhaseControls graph={graph} folded={folded} onFolded={onFolded} />}
        <StepFinder
          graph={graph}
          onFind={(id) => {
            const phase = foldedPhaseOf(
              graph.elements.find((e) => e.id === id),
              layout,
            );
            if (phase) onFolded(folded.filter((p) => p !== phase));
            onSelect(id);
          }}
        />
      </div>
      {unplaced.length > 0 && (
        <ToPlace
          graph={graph}
          ids={unplaced}
          selectedId={selectedId}
          onSelect={onSelect}
          onPlace={onPlace}
          placing={placing}
          error={placeError}
        />
      )}
      <div className="map-frame">
        <div
          ref={measure}
          className="map-frame__scroll"
          tabIndex={0}
          role="region"
          aria-label="The map: scroll with the arrow keys; plus and minus zoom in and out"
          onScroll={(event) => {
            const element = event.currentTarget;
            setFrame((f) => ({ ...f, left: element.scrollLeft, top: element.scrollTop }));
          }}
          onKeyDown={onKeyDown}
        >
          <MapStage
            graph={graph}
            layout={layout}
            lens={lens}
            view={view}
            scale={scale}
            selectedId={selectedId}
            onSelect={onSelect}
            withImages={withImages}
            routes={routes}
            volume={volume}
            onUnfold={(phase) => onFolded(folded.filter((p) => p !== phase))}
          />
        </div>
        {larger && frame.width > 0 && (
          <div className="map-frame__mini">
            <MapMinimap
              layout={layout}
              scale={scale}
              frame={frame}
              onJump={(x, y) => {
                const target = centreOn(x, y, scale, frame);
                scrollTo(target.left, target.top);
              }}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function PhaseControls({
  graph,
  folded,
  onFolded,
}: {
  graph: Graph;
  folded: readonly string[];
  onFolded: (phaseIds: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const phases = [...graph.phases].sort((a, b) => a.order - b.order);
  const shut = new Set(folded);
  const focus = phases.find((p) => !shut.has(p.id) && phases.every((q) => q.id === p.id || shut.has(q.id)));
  const label = folded.length === 0 ? "Phases" : focus ? `Focus: ${focus.name}` : `Phases (${folded.length} folded)`;
  return (
    <div className="popover-anchor">
      <Button aria-expanded={open} onClick={() => setOpen(!open)}>
        {label}
      </Button>
      <Popover open={open} title="Phases" onClose={() => setOpen(false)}>
        <div className="map-nav__phases">
          <label className="field">
            <span className="field__label">Focus on one phase</span>
            <select
              className="field__control"
              value={focus && folded.length > 0 ? focus.id : ""}
              onChange={(event) => {
                const keep = event.target.value;
                onFolded(keep ? phases.filter((p) => p.id !== keep).map((p) => p.id) : []);
              }}
            >
              <option value="">Every phase</option>
              {phases.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <fieldset className="map-nav__fold">
            <legend>Fold a phase into one box</legend>
            {phases.map((p) => (
              <label key={p.id} className="map-nav__check">
                <input
                  type="checkbox"
                  checked={shut.has(p.id)}
                  onChange={(event) =>
                    onFolded(event.target.checked ? [...folded, p.id] : folded.filter((x) => x !== p.id))
                  }
                />
                {p.name}
              </label>
            ))}
          </fieldset>
          <div className="map-nav__actions">
            <Button onClick={() => onFolded(phases.map((p) => p.id))}>Fold every phase</Button>
            <Button onClick={() => onFolded([])}>Unfold every phase</Button>
          </div>
        </div>
      </Popover>
    </div>
  );
}

function StepFinder({ graph, onFind }: { graph: Graph; onFind: (elementId: string) => void }) {
  const [text, setText] = useState("");
  const found = findSteps(graph, text);
  return (
    <div className="map-find">
      <label className="map-find__label">
        <span className="visually-hidden">Find a step by name or code</span>
        <input
          className="field__control map-find__input"
          type="search"
          placeholder="Find a step (name or S-nn)"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && found[0]) {
              onFind(found[0].id);
              setText("");
            }
          }}
        />
      </label>
      {text.trim() && (
        <ul className="map-find__results" aria-label="Steps found">
          {found.length === 0 && <li className="map-find__none">No step matches.</li>}
          {found.map((e) => (
            <li key={e.id}>
              <button
                type="button"
                className="btn btn--link"
                onClick={() => {
                  onFind(e.id);
                  setText("");
                }}
              >
                {e.code ? `${e.code} · ` : ""}
                {e.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ToPlace({
  graph,
  ids,
  selectedId,
  onSelect,
  onPlace,
  placing,
  error,
}: {
  graph: Graph;
  ids: readonly string[];
  selectedId: string | null;
  onSelect: (elementId: string) => void;
  onPlace?: ((elementId: string, roleId: string) => void) | undefined;
  placing: boolean;
  error: string | null;
}) {
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [hint, setHint] = useState<string | null>(null);
  const byId = new Map(graph.elements.map((e) => [e.id, e]));
  const roles = graph.roles;
  return (
    <section className="to-place" aria-labelledby="to-place-title">
      <h2 id="to-place-title" className="to-place__title">
        To place: {ids.length} {ids.length === 1 ? "step" : "steps"} without a lane
      </h2>
      <p className="to-place__note">
        No source names who does {ids.length === 1 ? "this step" : "these steps"}, so{" "}
        {ids.length === 1 ? "it is" : "they are"} kept here instead of on the map; the lines around{" "}
        {ids.length === 1 ? "it" : "them"} are joined up. {onPlace ? "Choose the lane each belongs in." : ""}
      </p>
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
      <ul className="to-place__list">
        {ids.map((id) => {
          const e = byId.get(id);
          if (!e) return null;
          const chosen = choice[id] ?? "";
          return (
            <li key={id} className={id === selectedId ? "to-place__item to-place__item--selected" : "to-place__item"}>
              <button type="button" className="btn btn--link to-place__step" onClick={() => onSelect(id)}>
                {e.code ? `${e.code} · ` : ""}
                {e.label}
              </button>
              {onPlace && (
                <span className="to-place__move">
                  <select
                    className="field__control"
                    aria-label={`Lane for ${e.label}`}
                    value={chosen}
                    onChange={(event) => {
                      setChoice({ ...choice, [id]: event.target.value });
                      setHint(null);
                    }}
                  >
                    <option value="">Choose a lane</option>
                    {roles.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                  <Button
                    onClick={() => {
                      if (placing) return;
                      if (!chosen) setHint(id);
                      else onPlace(id, chosen);
                    }}
                  >
                    {placing ? "Placing…" : "Place"}
                  </Button>
                  {hint === id && <span className="to-place__hint">Choose a lane first.</span>}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
