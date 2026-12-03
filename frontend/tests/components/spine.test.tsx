import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Spine, SpineStep, Stage } from "../../src/lib/spine";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp } from "../renderApp";

// Stages and common steps on Setup (PRD §3.21, R1a; DECISIONS 116, 118).
afterEach(() => vi.unstubAllGlobals());

const PATH = "/engagements/e1/setup";
const NAME_THE_WORK = "Name the work, not the person.";

function code(n: number) {
  return `S-${String(n).padStart(2, "0")}`;
}

/** A fake backend whose stages and steps behave like the real one (codes given in order on lock). */
function spineApi(start: Partial<Spine> = {}) {
  let spine: Spine = { stages: [], max_steps: 15, codes_from: 1, ...start };
  let next = 1;
  const id = (prefix: string) => `${prefix}${next++}`;
  const stage = (stageId: string) => spine.stages.find((s) => s.id === stageId) as Stage;
  const replaceStage = (updated: Stage) => {
    spine = { ...spine, stages: spine.stages.map((s) => (s.id === updated.id ? updated : s)) };
  };
  const routes = {
    "GET /api/engagements/e1": () => ({ body: { ...ENGAGEMENT, country: "SIN" } }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/roles": () => ({ body: [] }),
    "GET /api/engagements/e1/spine": () => ({ body: spine }),
    "POST /api/engagements/e1/stages": (body: unknown) => {
      const made: Stage = {
        id: id("st"),
        name: (body as { name: string }).name,
        order: spine.stages.length + 1,
        starts_when: "",
        ends_when: "",
        locked_at: null,
        steps: [],
      };
      spine = { ...spine, stages: [...spine.stages, made] };
      return { status: 201, body: spine };
    },
  };
  const dynamic = (key: string, body: unknown) => {
    const [method, url] = key.split(" ");
    const parts = (url ?? "").split("/");
    if (method === "POST" && parts[2] === "stages" && parts[4] === "steps") {
      const { name, kind, local } = body as { name: string; kind: string; local: boolean };
      if (/Alex/.test(name))
        return {
          status: 422,
          body: { error: { code: "VALIDATION", message: NAME_THE_WORK, details: { field: "name" } } },
        };
      const st = stage(parts[3] ?? "");
      const step: SpineStep = {
        id: id("sp"),
        code: st.locked_at ? code(spine.codes_from) : null,
        name,
        kind,
        order: st.steps.length + 1,
        milestone: "",
        local_to: local ? "SIN" : "",
      };
      if (st.locked_at) spine = { ...spine, codes_from: spine.codes_from + 1 };
      replaceStage({ ...st, steps: [...st.steps, step] });
      return { status: 201, body: spine };
    }
    if (method === "POST" && parts[2] === "stages" && parts[4] === "lock") {
      const st = stage(parts[3] ?? "");
      const steps = st.steps.map((s, i) => ({ ...s, code: code(spine.codes_from + i) }));
      spine = { ...spine, codes_from: spine.codes_from + steps.length };
      replaceStage({ ...st, steps, locked_at: "2026-12-01T09:00:00Z" });
      return { body: spine };
    }
    return null;
  };
  const api = fakeApi(routes);
  const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
  const original = fetchMock.getMockImplementation() as (url: string, init?: RequestInit) => Promise<Response>;
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url.split("?")[0] ?? url}`;
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    const answer = dynamic(key, body);
    if (!answer) return original(url, init);
    api.calls.push({ key, body });
    return new Response(JSON.stringify(answer.body), {
      status: answer.status ?? 200,
      headers: { "Content-Type": "application/json", "X-Request-ID": "req000000001" },
    });
  });
  return api;
}

const card = () => screen.getByRole("region", { name: "Stages and common steps" });

async function addStage(name: string) {
  await screen.findByRole("region", { name: "Stages and common steps" });
  const field = await within(card()).findByLabelText("New stage");
  fireEvent.change(field, { target: { value: name } });
  fireEvent.click(within(card()).getByRole("button", { name: "Add stage" }));
  return screen.findByRole("heading", { level: 3, name: new RegExp(name) });
}

async function addStep(stage: string, name: string) {
  const field = within(card()).getByLabelText(`New step in ${stage}`);
  fireEvent.change(field, { target: { value: name } });
  const form = field.closest("form") as HTMLElement;
  fireEvent.click(within(form).getByRole("button", { name: "Add step" }));
  await within(card()).findByText(name);
}

describe("Setup: stages and common steps", () => {
  it("says which stages came from the Capability Compass, with their ST-n (DECISIONS 131)", async () => {
    spineApi({
      stages: [
        { id: "s1", name: "Request and qualify", order: 1, starts_when: "", ends_when: "", locked_at: null, steps: [], compass_ref: "ST-1" },
        { id: "s2", name: "Archive", order: 2, starts_when: "", ends_when: "", locked_at: null, steps: [], compass_ref: null },
      ],
    });
    const { container } = renderApp(PATH);
    const region = await screen.findByRole("region", { name: "Stages and common steps" });
    expect(await within(region).findAllByText(/From the Capability Compass/)).toHaveLength(1);
    expect(within(region).getByText("ST-1")).toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("starts empty, adds a stage and explains what a lock needs", async () => {
    const { calls } = spineApi();
    const { container } = renderApp(PATH);
    expect(await within(await screen.findByRole("region", { name: "Stages and common steps" })).findByText(/No stage yet/)).toBeInTheDocument();
    await addStage("Accept & Secure");
    expect(calls.find((c) => c.key === "POST /api/engagements/e1/stages")?.body).toEqual({ name: "Accept & Secure" });
    expect(within(card()).getByText("Not locked yet · 0 of 15 steps")).toBeInTheDocument();
    expect(within(card()).getByText(/Add at least 2 steps to lock this stage/)).toBeInTheDocument();
    expect(within(card()).queryByRole("button", { name: "Lock the common steps…" })).toBeNull();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("locks a stage: the dialog says which codes, and locked steps can only be renamed", async () => {
    const { calls } = spineApi();
    renderApp(PATH);
    await addStage("Accept & Secure");
    await addStep("Accept & Secure", "Receive cargo");
    await addStep("Accept & Secure", "Screen cargo");
    fireEvent.click(within(card()).getByRole("button", { name: "Lock the common steps…" }));
    const dialog = await screen.findByRole("dialog", { name: "Lock the common steps of Accept & Secure?" });
    expect(within(dialog).getByText(/Its 2 steps get the codes S-01 to S-02, in this order/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Lock and give codes" }));
    expect(await within(card()).findByText(/Locked on/)).toBeInTheDocument();
    expect(calls.some((c) => c.key === "POST /api/stages/st1/lock")).toBe(true);
    const steps = within(card()).getByRole("list", { name: "Common steps of Accept & Secure" });
    expect(within(steps).getByText("S-01")).toBeInTheDocument();
    expect(within(steps).getByText("S-02")).toBeInTheDocument();
    expect(within(steps).getByRole("button", { name: "Edit Receive cargo" })).toBeInTheDocument();
    expect(within(steps).queryByRole("button", { name: "Remove Receive cargo" })).toBeNull();
    expect(within(steps).queryByRole("button", { name: "Move Screen cargo up" })).toBeNull();
    expect(within(card()).queryByRole("button", { name: "Remove stage" })).toBeNull();
    // After the lock, a step can be marked as this unit's own.
    fireEvent.click(within(card()).getByLabelText("Only in SIN (not a common step)"));
    await addStep("Accept & Secure", "Weigh at the dock");
    expect(calls.filter((c) => c.key === "POST /api/stages/st1/steps").at(-1)?.body).toMatchObject({
      name: "Weigh at the dock",
      local: true,
    });
    expect(within(steps).getByText("S-03")).toBeInTheDocument();
    expect(within(steps).getByText(/only in SIN/)).toBeInTheDocument();
  });

  it("shows the backend's message when a step names a person", async () => {
    spineApi();
    renderApp(PATH);
    await addStage("Build & Load");
    const field = within(card()).getByLabelText("New step in Build & Load");
    fireEvent.change(field, { target: { value: "Alex checks the ULD" } });
    fireEvent.click(within(field.closest("form") as HTMLElement).getByRole("button", { name: "Add step" }));
    expect(await within(card()).findByText(NAME_THE_WORK)).toBeInTheDocument();
  });

  it("says where the codes start when the map already gave some", async () => {
    spineApi({ codes_from: 127 });
    renderApp(PATH);
    expect(
      await within(await screen.findByRole("region", { name: "Stages and common steps" })).findByText(
        /already gives the codes up to S-126 .* will start at S-127/,
      ),
    ).toBeInTheDocument();
  });
});

describe("Setup: another unit from locked common steps", () => {
  it("offers another unit once a stage is locked, before anything is published", async () => {
    spineApi({
      stages: [
        {
          id: "st9",
          name: "Accept & Secure",
          order: 1,
          starts_when: "",
          ends_when: "",
          locked_at: "2026-12-01T09:00:00Z",
          steps: [],
        },
      ],
    });
    renderApp(PATH);
    const region = await screen.findByRole("region", { name: "The same process in another unit" });
    fireEvent.click(await within(region).findByRole("button", { name: "Map this process in another unit…" }));
    const dialog = await screen.findByRole("dialog", { name: "Map this process in another unit" });
    expect(within(dialog).getByText(/The stages and common steps come along with their codes: Accept & Secure/)).toBeInTheDocument();
  });

  it("explains what is missing when nothing is published or locked", async () => {
    spineApi();
    renderApp(PATH);
    const region = await screen.findByRole("region", { name: "The same process in another unit" });
    expect(await within(region).findByText(/Publish a version of this map, or lock a stage's common steps, first/)).toBeInTheDocument();
  });
});
