import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queueLine, rejectedLine, type ReviewQueue } from "../../src/lib/reviewQueue";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp, type Handler } from "../renderApp";
import { SAMPLE, graphFor, layoutFor } from "../sampleMap";

// Review by exception on a draft made on common steps (PRD §3.21, R2d; DECISIONS 126): one queue
// of at most 20 items, ranked by the server, each opening its step; "Confirm the remaining steps".
const VID = SAMPLE.graph.version.id;
const PATH = "/engagements/e1/review";
const DECISION = SAMPLE.graph.elements.find((e) => e.kind === "decision");

const QUEUE: ReviewQueue = {
  spine_mode: true,
  total: 3,
  limit: 20,
  rejected_claims: 2,
  items: [
    {
      kind: "decision_rights",
      title: `Decision rights unclear: S-03 ${DECISION?.label ?? ""}`,
      detail: "More than one role is accountable, or the accountable role is contested. Settle who is accountable, then confirm the step.",
      element_id: DECISION?.id ?? "x",
      code: "S-03",
    },
    {
      kind: "no_evidence",
      title: "No evidence yet: S-07 Brief the captain (Load and close)",
      detail: "No passage read describes it, so it isn't drawn.",
      element_id: null,
      code: "S-07",
    },
    {
      kind: "candidate",
      title: "Facts that fit no common step: jd_load_control_lead.docx",
      detail: "1 fact: make them a new common step, detail of a step, or out of scope under Common steps.",
      element_id: null,
      code: null,
    },
  ],
};

function backend(queue: ReviewQueue | null, extra: Record<string, Handler> = {}) {
  return fakeApi({
    "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/draft": () => ({
      body: { job: null, version: { id: VID, engagement_id: "e1", label: "v0.1", state: "draft",
        created_at: "2026-12-02T10:00:00+00:00" }, summary: null }, // prettier-ignore
    }),
    [`GET /api/versions/${VID}/graph`]: (_body, url) => ({ body: graphFor(url) }),
    [`GET /api/versions/${VID}/layout`]: (_body, url) => ({ body: layoutFor(url) }),
    ...(queue ? { [`GET /api/versions/${VID}/review-queue`]: () => ({ body: queue }) } : {}),
    ...Object.fromEntries(Object.entries(SAMPLE.elements).map(([id, e]) => [`GET /api/elements/${id}`, () => ({ body: e })])),
    ...extra,
  });
}

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const panel = () => screen.findByRole("region", { name: "Review queue" });

describe("Review: the review queue (R2d)", () => {
  it("lists what needs Eric, most important first, and counts the rejected facts", async () => {
    backend(QUEUE);
    const { container } = renderApp(PATH);
    const region = await panel();
    expect(within(region).getByText("3 items need you, the most important first.")).toBeInTheDocument();
    const items = within(within(region).getByRole("list", { name: "Items to review, most important first" })).getAllByRole(
      "listitem",
    );
    expect(items.map((i) => within(i).getByText(/:/, { selector: ".review-queue__item-title" }).textContent)).toEqual(
      QUEUE.items.map((i) => i.title),
    );
    expect(within(items[0] as HTMLElement).getByRole("button", { name: "Open the step" })).toBeInTheDocument();
    expect(within(items[1] as HTMLElement).getByRole("button", { name: "Go to Common steps" })).toBeInTheDocument();
    expect(within(region).getByText(/2 facts failed a check and were kept off the map./)).toBeInTheDocument();
    expect(within(region).getByRole("link", { name: "See them under Rejected claims" })).toHaveAttribute(
      "href",
      "/engagements/e1/review?tab=rejected",
    );
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("opens the step an item is about", async () => {
    const { calls } = backend(QUEUE);
    renderApp(PATH);
    const region = await panel();
    fireEvent.click(within(region).getAllByRole("button", { name: "Open the step" })[0] as HTMLElement);
    await waitFor(() => expect(calls.some((c) => c.key === `GET /api/elements/${DECISION?.id ?? ""}`)).toBe(true));
  });

  it("offers to confirm the remaining steps, which raised no item", async () => {
    backend(QUEUE, {
      [`POST /api/versions/${VID}/accept-remaining`]: () => ({
        body: { accepted: 8, skipped: [{ element_id: DECISION?.id, label: DECISION?.label, reason: "Decision rights unclear: settle who is accountable first." }] },
      }),
    });
    renderApp(PATH);
    const next = await screen.findByRole("region", { name: "What to do next" });
    fireEvent.click(await within(next).findByRole("button", { name: "Confirm the remaining 10 steps…" }));
    const dialog = screen.getByRole("dialog", { name: "Confirm the remaining steps?" });
    expect(within(dialog).getByText(/They raised no review queue item/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText(`Confirmed 8 steps as drafted. 1 step still needs you: ${DECISION?.label ?? ""}.`)).toBeInTheDocument();
  });

  it("is not shown on a draft not made on common steps", async () => {
    backend(null);
    renderApp(PATH);
    const next = await screen.findByRole("region", { name: "What to do next" });
    expect(await within(next).findByRole("button", { name: "Accept 10 steps as drafted…" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Review queue" })).toBeNull();
  });

  it("says how many are shown when there are more than the limit, and words the rejected count", () => {
    expect(queueLine({ ...QUEUE, total: 34, items: Array(20).fill(QUEUE.items[0]) })).toBe(
      "20 of 34 shown, the most important first. The next ones appear as you settle these.",
    );
    expect(queueLine({ ...QUEUE, total: 1, items: QUEUE.items.slice(0, 1) })).toBe("1 item needs you, the most important first.");
    expect(queueLine({ ...QUEUE, total: 0, items: [] })).toMatch(/^Nothing needs you here/);
    expect(rejectedLine(1)).toBe("1 fact failed a check and was kept off the map.");
  });
});
