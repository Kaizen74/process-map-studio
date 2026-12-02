import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Proposal, ProposalView, Spine, Stage } from "../../src/lib/spine";
import { proposalCost } from "../../src/lib/spine";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp } from "../renderApp";

// Claude proposes the common steps (PRD §3.21, R1c; DECISIONS 120).
afterEach(() => vi.unstubAllGlobals());

const PATH = "/engagements/e1/setup";
const STAGE: Stage = {
  id: "st1",
  name: "Accept & Secure",
  order: 1,
  starts_when: "",
  ends_when: "",
  locked_at: null,
  steps: [],
};
const PROPOSAL: Proposal = {
  job_id: "j1",
  created_at: "2026-12-01T09:00:00+00:00",
  model: "a-model",
  instructions: "SP_propose v1",
  documents: [
    { source_id: "s1", filename: "sop_sin.docx" },
    { source_id: "s2", filename: "sop_lhr.docx" },
  ],
  steps: [
    {
      n: 1,
      name: "Book a truck dock slot",
      kind: "activity",
      milestone: "",
      evidence: [
        { source_id: "s1", filename: "sop_sin.docx", segment_id: "g2", anchor: "¶ 2", quote: "The shipper books a truck dock slot before arrival." },
        { source_id: "s2", filename: "sop_lhr.docx", segment_id: "g9", anchor: "¶ 2", quote: "Trucks must hold a slot booked in advance." },
      ],
    },
    {
      n: 2,
      name: "Weigh the cargo",
      kind: "activity",
      milestone: "RCS",
      evidence: [{ source_id: "s1", filename: "sop_sin.docx", segment_id: "g3", anchor: "¶ 3", quote: "weighs the cargo on the dock scale" }],
    },
    {
      n: 3,
      name: "Refer a weight difference",
      kind: "decision",
      milestone: "",
      evidence: [{ source_id: "s1", filename: "sop_sin.docx", segment_id: "g4", anchor: "¶ 4", quote: "refers the shipment to the supervisor" }],
    },
  ],
  checklist: [
    { item: "RCS", mentioned: true, evidence: null },
    { item: "FOH", mentioned: false, evidence: null },
  ],
  left_out: 3,
  used: [],
};

function api({ price = true, characters = 38_200 } = {}) {
  let stage = STAGE;
  let proposal: Proposal | null = null;
  let polls = 0;
  const view = (): ProposalView => ({
    stage_id: "st1",
    documents: [
      { source_id: "s1", filename: "sop_sin.docx", sections: 2, characters, linked: true },
      { source_id: "s2", filename: "sop_lhr.docx", sections: 1, characters: 4_000, linked: false },
      { source_id: "s3", filename: "sop_dxb.docx", sections: 1, characters: 3_000, linked: false },
      { source_id: "s4", filename: "sop_hkg.docx", sections: 1, characters: 3_000, linked: false },
    ],
    max_documents: 3,
    max_characters: 150_000,
    price_per_million: price ? { input: 5, output: 25 } : null,
    proposal,
  });
  const spine = (): Spine => ({ stages: [stage], max_steps: 15, codes_from: 1 });
  return fakeApi({
    "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/roles": () => ({ body: [] }),
    "GET /api/engagements/e1/spine": () => ({ body: spine() }),
    "GET /api/stages/st1/proposal": () => ({ body: view() }),
    "POST /api/stages/st1/propose": () => ({ status: 202, body: { job_id: "j1", stage_id: "st1" } }),
    "GET /api/jobs/j1": () => {
      polls += 1;
      if (polls < 2) return { body: { id: "j1", status: "running", message: "", error: "" } };
      proposal = PROPOSAL;
      return {
        body: {
          id: "j1",
          status: "done",
          message: "Claude proposed 3 steps. 3 were left out because they failed the checks.",
          error: "",
        },
      };
    },
    "POST /api/stages/st1/proposal/use": (body) => {
      const numbers = (body as { steps: number[] }).steps;
      stage = {
        ...stage,
        steps: numbers.map((n, i) => {
          const s = PROPOSAL.steps.find((p) => p.n === n);
          return { id: `sp${n}`, code: null, name: s?.name ?? "", kind: s?.kind ?? "activity", order: i + 1, milestone: s?.milestone ?? "", local_to: "" };
        }),
      };
      proposal = proposal && { ...proposal, used: numbers };
      return { body: spine() };
    },
  });
}

async function openPanel() {
  const card = await screen.findByRole("region", { name: "Stages and common steps" });
  fireEvent.click(await within(card).findByRole("button", { name: "Ask Claude to propose steps…" }));
  return screen.findByRole("region", { name: "Proposed steps for Accept & Secure" });
}

describe("Setup: Claude proposes the common steps", () => {
  it("starts from the documents linked to the stage and says what it costs at most", async () => {
    api();
    const { container } = renderApp(PATH);
    const panel = await openPanel();
    const sin = await within(panel).findByLabelText("sop_sin.docx · 2 sections linked to this stage · 38,200 characters");
    expect(sin).toBeChecked();
    expect(within(panel).getByLabelText("sop_lhr.docx · 1 section · 4,000 characters")).not.toBeChecked();
    expect(
      within(panel).getByText(
        `Claude reads 38,200 characters. At today's prices this costs at most about US$${proposalCost(38_200, { input: 5, output: 25 }).toFixed(2)}.`,
      ),
    ).toBeInTheDocument();
    expect(proposalCost(38_200, { input: 5, output: 25 })).toBe(0.17);
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("explains what is missing instead of offering Propose", async () => {
    api({ characters: 149_000 });
    renderApp(PATH);
    const panel = await openPanel();
    const sin = await within(panel).findByLabelText(/^sop_sin\.docx/);
    fireEvent.click(within(panel).getByLabelText(/^sop_lhr\.docx/));
    expect(within(panel).getByText(/These sections are too long to send at once \(153,000 of at most 150,000 characters\)/)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Propose steps" })).toBeNull();
    fireEvent.click(sin);
    fireEvent.click(within(panel).getByLabelText(/^sop_dxb\.docx/));
    fireEvent.click(within(panel).getByLabelText(/^sop_hkg\.docx/));
    fireEvent.click(within(panel).getByLabelText(/^sop_sin\.docx/));
    expect(within(panel).getByText("Tick at most 3 documents.")).toBeInTheDocument();
    for (const name of [/^sop_sin\.docx/, /^sop_lhr\.docx/, /^sop_dxb\.docx/, /^sop_hkg\.docx/])
      fireEvent.click(within(panel).getByLabelText(name));
    expect(within(panel).getByText("Tick at least one document.")).toBeInTheDocument();
  });

  it("has no price when the price list doesn't know the model", async () => {
    api({ price: false });
    renderApp(PATH);
    const panel = await openPanel();
    expect(await within(panel).findByText(/The price list has no price for the current model/)).toBeInTheDocument();
  });

  it("proposes, shows each step with its quotes, and adds only the ticked steps", async () => {
    const { calls } = api();
    renderApp(PATH);
    const panel = await openPanel();
    fireEvent.change(await within(panel).findByLabelText("Industry milestones to check (optional)"), {
      target: { value: "RCS, FOH; RCS" },
    });
    fireEvent.click(within(panel).getByLabelText(/^sop_lhr\.docx/));
    fireEvent.click(within(panel).getByRole("button", { name: "Propose steps" }));
    expect(
      await within(panel).findByText("Claude proposed 3 steps. 3 were left out because they failed the checks.", {}, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.key === "POST /api/stages/st1/propose")?.body).toEqual({
      source_ids: ["s1", "s2"],
      checklist: ["RCS", "FOH"],
    });
    const list = await within(panel).findByRole("list", { name: "Proposed steps" });
    expect(list).toHaveTextContent("sop_lhr.docx · ¶ 2: “Trucks must hold a slot booked in advance.”");
    expect(within(panel).getByText(/Not mentioned in these documents: FOH/)).toBeInTheDocument();
    expect(within(panel).getByText(/3 more steps were left out because they failed the checks/)).toBeInTheDocument();
    fireEvent.click(within(list).getByLabelText("3. Refer a weight difference · Decision"));
    fireEvent.click(within(panel).getByRole("button", { name: "Add the 2 ticked steps" }));
    const steps = await screen.findByRole("list", { name: "Common steps of Accept & Secure" });
    expect(await within(steps).findByText("Book a truck dock slot")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "POST /api/stages/st1/proposal/use")?.body).toEqual({ steps: [1, 2] });
    expect(await within(panel).findByText(/Weigh the cargo/)).toBeInTheDocument();
  });
});
