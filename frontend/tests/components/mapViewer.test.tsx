import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MapMinimap, MapStage } from "../../src/components/map";
import { MapViewer, type MapViewerProps } from "../../src/features/review/MapViewer";
import {
  centreOn,
  findSteps,
  fitWidth,
  foldedPhaseOf,
  inView,
  percent,
  wholeMap,
  zoomStep,
} from "../../src/lib/mapView";
import type { Layout } from "../../src/lib/mapTypes";
import { seriousViolations } from "../axe";
import { SAMPLE, elementByLabel } from "../sampleMap";

// R0 (DECISIONS 117), after Eric's 126-step draft could only be seen at 25% browser zoom: the map
// scrolls both ways in a frame, zooms, shows a minimap, folds and focuses phases, finds a step,
// and lists steps with no lane apart. The folded layout is the backend's (sample_map.json).

afterEach(() => vi.restoreAllMocks());

const GRAPH = SAMPLE.view_graphs.done;
const DONE = SAMPLE.views.done;
const FOLDED = SAMPLE.views.done_folded;

/** A step drawn in the As done view. */
function doneStep() {
  const step = GRAPH.elements.find((e) => e.kind === "activity");
  if (!step) throw new Error("no activity in As done");
  return step;
}

function viewer(overrides: Partial<MapViewerProps> = {}) {
  const props: MapViewerProps = {
    graph: GRAPH,
    layout: DONE,
    lens: "plain",
    view: "done",
    selectedId: null,
    onSelect: vi.fn(),
    folded: [],
    onFolded: vi.fn(),
    ...overrides,
  };
  return { props, ...render(<MapViewer {...props} />) };
}

describe("zoom, scroll and where things are (pure)", () => {
  it("fits the width with a floor, fits the whole map both ways, and steps the zoom", () => {
    expect(fitWidth(2000, 1112)).toBe(1);
    expect(fitWidth(300, 9000)).toBe(0.5); // Fit width never goes below half size: it scrolls
    expect(wholeMap(900, 600, { w: 9000, h: 3000 })).toBeCloseTo(0.1); // the 126-step map
    expect(wholeMap(900, 600, { w: 1800, h: 600 })).toBeCloseTo(0.5);
    expect(wholeMap(900, 600, { w: 600, h: 300 })).toBe(1); // never larger than 100%
    expect(zoomStep(0.62, 1)).toBe(0.67);
    expect(zoomStep(0.62, -1)).toBe(0.5);
    expect(zoomStep(1.5, 1)).toBe(1.5);
    expect(zoomStep(0.1, -1)).toBe(0.1);
    expect(percent(0.666)).toBe("67%");
  });

  it("knows whether a step is in view and where to scroll to centre it", () => {
    const frame = { left: 0, top: 0, width: 400, height: 300 };
    expect(inView({ x: 10, y: 10, w: 100, h: 50 }, 1, frame)).toBe(true);
    expect(inView({ x: 500, y: 10, w: 100, h: 50 }, 1, frame)).toBe(false);
    expect(inView({ x: 500, y: 10, w: 100, h: 50 }, 0.5, frame)).toBe(true);
    expect(centreOn(1000, 400, 1, frame)).toEqual({ left: 800, top: 250 });
    expect(centreOn(10, 10, 1, frame)).toEqual({ left: 0, top: 0 });
  });

  it("finds steps by code first, then by name", () => {
    const step = elementByLabel("Draft load plan");
    expect(findSteps(GRAPH, step.code ?? "")[0]?.id).toBe(step.id);
    expect(findSteps(GRAPH, "load plan").map((e) => e.label)).toContain("Draft load plan");
    expect(findSteps(GRAPH, "   ")).toEqual([]);
  });

  it("says which folded phase holds a step", () => {
    const fold = FOLDED.folded?.[0];
    expect(fold).toBeDefined();
    const inside = GRAPH.elements.find((e) => e.phase_id === fold?.phase_id);
    expect(foldedPhaseOf(inside, FOLDED)).toBe(fold?.phase_id);
    expect(foldedPhaseOf(inside, DONE)).toBeNull();
  });
});

describe("the map viewer", () => {
  it("offers Fit width, Whole map and 100%, zoom buttons with the level, and a focusable frame", async () => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(500);
    const { container } = viewer();
    const stage = () => container.querySelector<HTMLElement>(".map-stage");
    expect(screen.getByRole("button", { name: "Fit width" })).toHaveAttribute("aria-pressed", "true");
    expect(stage()?.style.transform).toBe(`scale(${Math.max(0.5, Math.min(1, 500 / DONE.canvas.w))})`);
    fireEvent.click(screen.getByRole("button", { name: "100%" }));
    expect(stage()?.style.transform).toBe("scale(1)");
    expect(screen.getByText("100%", { selector: ".map-nav__percent" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(stage()?.style.transform).toBe("scale(0.75)");
    expect(screen.getByRole("button", { name: "100%" })).toHaveAttribute("aria-pressed", "false");
    const frame = screen.getByRole("region", { name: /The map: scroll with the arrow keys/ });
    expect(frame).toHaveAttribute("tabindex", "0");
    fireEvent.keyDown(frame, { key: "+" });
    expect(stage()?.style.transform).toBe("scale(1)");
    fireEvent.keyDown(frame, { key: "-" });
    expect(stage()?.style.transform).toBe("scale(0.75)");
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("shows the minimap when the map is larger than its frame, and jumps there on a click", () => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(200);
    const { container } = viewer();
    fireEvent.click(screen.getByRole("button", { name: "100%" }));
    const mini = screen.getByTestId("map-minimap");
    expect(mini).toHaveAttribute("aria-hidden", "true");
    expect(mini.querySelectorAll(".map-minimap__node")).toHaveLength(DONE.nodes.length);
    vi.spyOn(mini, "getBoundingClientRect").mockReturnValue({ left: 0, top: 0 } as DOMRect);
    fireEvent.click(mini, { clientX: 90, clientY: 30 });
    const scroll = container.querySelector<HTMLElement>(".map-frame__scroll");
    expect(scroll?.scrollLeft).toBeGreaterThan(0);
  });

  it("has no minimap when the whole map fits", () => {
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(20000);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(20000);
    viewer();
    expect(screen.queryByTestId("map-minimap")).toBeNull();
  });

  it("focuses on one phase by folding every other, and folds or unfolds one at a time", () => {
    const onFolded = vi.fn();
    viewer({ onFolded });
    fireEvent.click(screen.getByRole("button", { name: "Phases" }));
    const [first, ...rest] = [...GRAPH.phases].sort((a, b) => a.order - b.order);
    fireEvent.change(screen.getByRole("combobox", { name: "Focus on one phase" }), {
      target: { value: first?.id },
    });
    expect(onFolded).toHaveBeenLastCalledWith(rest.map((p) => p.id));
    fireEvent.click(screen.getByRole("checkbox", { name: first?.name ?? "" }));
    expect(onFolded).toHaveBeenLastCalledWith([first?.id]);
    fireEvent.click(screen.getByRole("button", { name: "Unfold every phase" }));
    expect(onFolded).toHaveBeenLastCalledWith([]);
  });

  it("names the focused phase on its button", () => {
    const [first, ...rest] = [...GRAPH.phases].sort((a, b) => a.order - b.order);
    viewer({ folded: rest.map((p) => p.id) });
    expect(screen.getByRole("button", { name: `Focus: ${first?.name}` })).toBeInTheDocument();
  });

  it("draws a folded phase as one box that unfolds on a click", async () => {
    const onFolded = vi.fn();
    const fold = FOLDED.folded?.[0];
    const { container } = viewer({ layout: FOLDED, folded: [fold?.phase_id ?? ""], onFolded });
    const steps = `${fold?.step_count} ${fold?.step_count === 1 ? "step" : "steps"}`;
    const box = screen.getByRole("button", { name: `${fold?.label}: phase folded, ${steps}. Unfold` });
    fireEvent.click(box);
    expect(onFolded).toHaveBeenLastCalledWith([]);
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("finds a step by name and selects it, unfolding its phase first", () => {
    const onSelect = vi.fn();
    const onFolded = vi.fn();
    const fold = FOLDED.folded?.[0];
    const inside = GRAPH.elements.find((e) => e.phase_id === fold?.phase_id && e.kind === "activity");
    viewer({ layout: FOLDED, folded: [fold?.phase_id ?? ""], onSelect, onFolded });
    fireEvent.change(screen.getByRole("searchbox", { name: "Find a step by name or code" }), {
      target: { value: inside?.label },
    });
    const results = screen.getByRole("list", { name: "Steps found" });
    fireEvent.click(within(results).getAllByRole("button")[0] as HTMLElement);
    expect(onFolded).toHaveBeenCalledWith([]);
    expect(onSelect).toHaveBeenCalledWith(inside?.id);
  });

  it("says when no step matches", () => {
    viewer();
    fireEvent.change(screen.getByRole("searchbox", { name: "Find a step by name or code" }), {
      target: { value: "zzz" },
    });
    expect(screen.getByText("No step matches.")).toBeInTheDocument();
  });

  it("lists steps with no lane under To place, and places one in a lane", async () => {
    const lost = doneStep();
    const layout: Layout = { ...DONE, unplaced: [lost.id] };
    const onPlace = vi.fn();
    const onSelect = vi.fn();
    const { container } = viewer({ layout, onPlace, onSelect });
    const list = screen.getByRole("region", { name: "To place: 1 step without a lane" });
    fireEvent.click(within(list).getByRole("button", { name: new RegExp(lost.label) }));
    expect(onSelect).toHaveBeenCalledWith(lost.id);
    fireEvent.click(screen.getByRole("button", { name: "Place" }));
    expect(screen.getByText("Choose a lane first.")).toBeInTheDocument(); // never a dead button
    const lane = GRAPH.roles[0];
    fireEvent.change(screen.getByRole("combobox", { name: `Lane for ${lost.label}` }), {
      target: { value: lane?.id },
    });
    fireEvent.click(screen.getByRole("button", { name: "Place" }));
    expect(onPlace).toHaveBeenCalledWith(lost.id, lane?.id);
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("lists steps to place without lane choices where the version can't change", () => {
    const lost = doneStep();
    viewer({ layout: { ...DONE, unplaced: [lost.id] } });
    expect(screen.queryByRole("combobox", { name: `Lane for ${lost.label}` })).toBeNull();
  });
});

describe("the map components", () => {
  it("draws the minimap's frame where the view is", () => {
    render(
      <MapMinimap layout={DONE} scale={1} frame={{ left: 0, top: 0, width: 300, height: 200 }} onJump={vi.fn()} />,
    );
    const seen = screen.getByTestId("map-minimap").querySelector<HTMLElement>(".map-minimap__frame");
    expect(seen?.style.left).toBe("0px");
    expect(Number.parseFloat(seen?.style.width ?? "0")).toBeGreaterThan(0);
  });

  it("leaves a folded box closed when there is nothing to unfold it with", () => {
    render(
      <MapStage graph={GRAPH} layout={FOLDED} lens="plain" scale={1} selectedId={null} onSelect={vi.fn()} />,
    );
    const fold = FOLDED.folded?.[0];
    expect(screen.getByRole("button", { name: new RegExp(`^${fold?.label}: phase folded`) })).toBeDisabled();
  });
});
