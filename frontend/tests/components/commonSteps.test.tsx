import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DraftState } from "../../src/api/types";
import type { CandidateChoice, CommonSteps } from "../../src/lib/commonSteps";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp } from "../renderApp";
import { SAMPLE, graphFor, layoutFor } from "../sampleMap";

// The common steps of a draft on Review (PRD §3.21, R2b; DECISIONS 124).
const VID = SAMPLE.graph.version.id;
const PATH = "/engagements/e1/review";
const FIRST = SAMPLE.graph.elements.find((e) => e.kind === "activity");

const DRAFTED: DraftState = {
  job: null,
  version: { id: VID, engagement_id: "e1", label: "v0.1", state: "draft", created_at: "2026-12-01T10:00:00+00:00" },
  summary: { steps: 8, needs_check: 0, verified: 21, rejected: 0, open_questions: 5, scrubbed: 0 },
};

const VIEW: CommonSteps = {
  spine_mode: true,
  no_evidence: 1,
  stages: [
    {
      id: "st1",
      name: "Plan the load",
      order: 1,
      steps: [{ id: "a", code: "S-01", name: FIRST?.label ?? "Draft load plan", kind: "activity", on_map: true, element_id: FIRST?.id ?? "x" }],
    },
    {
      id: "st2",
      name: "Load and close",
      order: 2,
      steps: [{ id: "b", code: "S-07", name: "Brief the captain", kind: "activity", on_map: false, element_id: null }],
    },
  ],
  candidates: [
    {
      id: "c1",
      source: "jd_load_control_lead.docx",
      section: "",
      status: "open",
      resolution: "",
      claims: [{ id: "k1", text: "The Load Control Lead is accountable for load control compliance.", quote: "Accountable for load control compliance." }],
    },
  ],
};

function backend(view: CommonSteps = VIEW) {
  let current = view;
  return fakeApi({
    "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/draft": () => ({ body: DRAFTED }),
    [`GET /api/versions/${VID}/graph`]: (_body, url) => ({ body: graphFor(url) }),
    [`GET /api/versions/${VID}/layout`]: (_body, url) => ({ body: layoutFor(url) }),
    [`GET /api/versions/${VID}/common-steps`]: () => ({ body: current }),
    "PUT /api/spine-candidates/c1": (body) => {
      const choice = body as CandidateChoice;
      const resolution =
        choice.action === "new_step"
          ? `New common step S-08 ${choice.name}: drawn at the next refresh.`
          : choice.action === "detail"
            ? "Detail of Draft load plan."
            : "Out of scope: listed under Outside this flow.";
      const candidates = current.candidates.map((c) => ({ ...c, status: choice.action, resolution }));
      current = { ...current, candidates };
      return { body: current };
    },
  });
}

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const panel = () => screen.findByRole("region", { name: "Common steps" });

describe("Review: common steps (R2b)", () => {
  it("says how many common steps are on the map and lists those with no evidence yet", async () => {
    backend();
    const { container } = renderApp(PATH);
    const region = await panel();
    expect(within(region).getByText("1 of 2 common steps are on the map. 1 has no evidence yet.")).toBeInTheDocument();
    const missing = within(region).getByRole("list", { name: "Common steps with no evidence yet" });
    expect(missing).toHaveTextContent("S-07 Brief the captain (Load and close): no passage read describes it yet.");
    const facts = within(region).getByRole("list", { name: "Facts that fit no common step" });
    expect(facts).toHaveTextContent("jd_load_control_lead.docx");
    expect(facts).toHaveTextContent("“Accountable for load control compliance.”");
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("makes a group of facts a new common step, explaining what is missing first", async () => {
    const { calls } = backend();
    renderApp(PATH);
    const region = await panel();
    fireEvent.change(within(region).getByLabelText("What are these facts?"), { target: { value: "new_step" } });
    expect(within(region).getByText("Type the new common step's name.")).toBeInTheDocument();
    expect(within(region).queryByRole("button", { name: "Save" })).toBeNull();
    fireEvent.change(within(region).getByLabelText("Stage"), { target: { value: "st2" } });
    fireEvent.change(within(region).getByLabelText("New common step"), {
      target: { value: "Check load control compliance" },
    });
    fireEvent.click(within(region).getByRole("button", { name: "Save" }));
    expect(
      await within(region).findByText(/New common step S-08 Check load control compliance: drawn at the next refresh./),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/spine-candidates/c1")?.body).toEqual({
      action: "new_step",
      stage_id: "st2",
      name: "Check load control compliance",
      kind: "activity",
    });
  });

  it("makes them detail of a step on the map, or out of scope", async () => {
    const { calls } = backend();
    renderApp(PATH);
    const region = await panel();
    fireEvent.change(within(region).getByLabelText("What are these facts?"), { target: { value: "detail" } });
    fireEvent.change(within(region).getByLabelText("Step"), { target: { value: FIRST?.id } });
    fireEvent.click(within(region).getByRole("button", { name: "Save" }));
    expect(await within(region).findByText(/Detail of Draft load plan./)).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/spine-candidates/c1")?.body).toEqual({
      action: "detail",
      element_id: FIRST?.id,
    });
  });

  it("shows nothing for a draft not made on common steps", async () => {
    backend({ spine_mode: false, stages: [], no_evidence: 0, candidates: [] });
    renderApp(PATH);
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("region", { name: "Common steps" })).toBeNull();
  });
});
