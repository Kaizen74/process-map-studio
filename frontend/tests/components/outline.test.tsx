import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Segment, Source } from "../../src/api/types";
import type { OutlineSection, SectionChoice, SourceOutline } from "../../src/lib/outline";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp } from "../renderApp";

// What to read in a document on Sources (PRD §3.21, R1b; DECISIONS 119).
afterEach(() => vi.unstubAllGlobals());

const PATH = "/engagements/e1/sources";

const MANUAL: Source = {
  id: "s1",
  engagement_id: "e1",
  kind: "manual",
  filename: "SOP_Section_04.pdf",
  format: "pdf",
  mime: "",
  version_date: "",
  owner: "",
  controlled_copy: false,
  text_status: "ready",
  error: "",
  segment_count: 40,
  ocr_pages: [],
  suggested_images: 0,
  created_at: "2026-12-01T09:00:00+00:00",
};

function section(key: string, title: string, extra: Partial<OutlineSection> = {}): OutlineSection {
  return {
    key,
    title,
    kind: "section",
    page_from: 1,
    page_to: 1,
    passages: 5,
    characters: 1000,
    flowchart: false,
    suggested: "include",
    use: "include",
    stage_id: null,
    ...extra,
  };
}

const SECTIONS: OutlineSection[] = [
  section("k0", "Before the first section", { kind: "front", page_from: 1, page_to: 2, suggested: "out" }),
  section("k1", "5. TRUCK DOCK SLOT BOOKING", { page_from: 3, page_to: 6, characters: 3000 }),
  section("k2", "9. LIST OF PERMIT CODES", { page_from: 7, page_to: 9, suggested: "reference" }),
  section("k3", "Appendix A - Flowchart II", { kind: "appendix", page_from: 10, page_to: 10, flowchart: true }),
];

function outlineOf(sections: OutlineSection[], chosen: boolean): SourceOutline {
  const read = sections.filter((s) => s.use === "include");
  return {
    source_id: "s1",
    chosen,
    sections,
    totals: {
      sections: sections.length,
      read: read.length,
      reference: sections.filter((s) => s.use === "reference").length,
      out: sections.filter((s) => s.use === "out").length,
      pages: 10,
      pages_read: 10,
      characters: sections.reduce((n, s) => n + s.characters, 0),
      characters_read: read.reduce((n, s) => n + s.characters, 0),
    },
  };
}

function api(extraStages = false) {
  let outline = outlineOf(SECTIONS, false);
  const passage: Segment = {
    id: "g1",
    seq: 1,
    anchor: "p. 7",
    page: 7,
    section: "9. LIST OF PERMIT CODES",
    speaker_role: null,
    text: "P01 Dangerous goods",
    cited: false,
    instruction_like: false,
    not_read: true,
  };
  return fakeApi({
    "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/sources": () => ({ body: [MANUAL] }),
    "GET /api/engagements/e1/roles": () => ({ body: [] }),
    "GET /api/engagements/e1/redaction-terms": () => ({ body: [] }),
    "GET /api/sources/s1": () => ({ body: MANUAL }),
    "GET /api/sources/s1/segments": () => ({
      body: { segments: [passage], total: 1, page: 1, pages: 1, coverage_pct: 40 },
    }),
    "GET /api/engagements/e1/spine": () => ({
      body: {
        stages: extraStages
          ? [{ id: "st1", name: "Accept & Secure", order: 1, starts_when: "", ends_when: "", locked_at: null, steps: [] }]
          : [],
        max_steps: 15,
        codes_from: 1,
      },
    }),
    "GET /api/sources/s1/outline": () => ({ body: outline }),
    "PUT /api/sources/s1/outline": (body) => {
      const chosen = (body as { sections: SectionChoice[] }).sections;
      const sections = SECTIONS.map((s) => {
        const c = chosen.find((x) => x.key === s.key);
        return c ? { ...s, use: c.use, stage_id: c.stage_id ?? null } : s;
      });
      outline = outlineOf(sections, chosen.length > 0);
      return { body: outline };
    },
  });
}

async function openCard() {
  renderApp(PATH);
  fireEvent.click(await screen.findByRole("button", { name: "SOP_Section_04.pdf" }));
  const card = await screen.findByRole("region", { name: "What to read in this document" });
  await within(card).findByRole("list", { name: "Sections of SOP_Section_04.pdf" });
  return card;
}

const choice = (card: HTMLElement, title: string) =>
  within(card).getByRole("combobox", { name: `What to do with ${title}` });

describe("Sources: what to read in a document", () => {
  it("shows the sections with pages and the flowchart, read whole until chosen", async () => {
    api();
    const { container } = renderApp(PATH);
    fireEvent.click(await screen.findByRole("button", { name: "SOP_Section_04.pdf" }));
    const card = await screen.findByRole("region", { name: "What to read in this document" });
    expect(await within(card).findByText("Not chosen yet: the whole document is read (4 sections).")).toBeInTheDocument();
    const rows = within(within(card).getByRole("list", { name: "Sections of SOP_Section_04.pdf" })).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(rows[1]).toHaveTextContent("5. TRUCK DOCK SLOT BOOKING");
    expect(rows[1]).toHaveTextContent("Section · pp. 3–6 · 5 passages");
    expect(rows[3]).toHaveTextContent("Flowchart");
    expect(rows[3]).toHaveTextContent("p. 10");
    // The suggestion shows where it differs from what is read.
    expect(rows[0]).toHaveTextContent("suggested: Leave out");
    expect(within(card).queryByRole("button", { name: "Read the whole document" })).toBeNull();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("uses the suggestions, saves them and says what the next draft reads", async () => {
    const { calls } = api();
    const card = await openCard();
    fireEvent.click(within(card).getByRole("button", { name: "Use the suggestions" }));
    expect(choice(card, "Before the first section")).toHaveValue("out");
    expect(choice(card, "9. LIST OF PERMIT CODES")).toHaveValue("reference");
    expect(within(card).getByText(/Reading 2 of 4 sections · pages: 5 of 10 · about 67% of the text · not saved yet/)).toBeInTheDocument();
    fireEvent.click(within(card).getByRole("button", { name: "Save what to read" }));
    expect(await within(card).findByText("Saved. The next draft reads only the sections marked Read.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/sources/s1/outline")?.body).toEqual({
      sections: [
        { key: "k0", use: "out" },
        { key: "k1", use: "include" },
        { key: "k2", use: "reference" },
        { key: "k3", use: "include" },
      ],
    });
    // Once chosen, the whole document can be read again.
    fireEvent.click(within(card).getByRole("button", { name: "Read the whole document" }));
    expect(await within(card).findByText("Saved. The next draft reads the whole document.")).toBeInTheDocument();
    expect(calls.filter((c) => c.key === "PUT /api/sources/s1/outline").at(-1)?.body).toEqual({ sections: [] });
  });

  it("links a section that is read to a stage", async () => {
    const { calls } = api(true);
    const card = await openCard();
    const stage = within(card).getByRole("combobox", { name: "Stage of 5. TRUCK DOCK SLOT BOOKING" });
    fireEvent.change(stage, { target: { value: "st1" } });
    fireEvent.change(choice(card, "9. LIST OF PERMIT CODES"), { target: { value: "reference" } });
    expect(within(card).queryByRole("combobox", { name: "Stage of 9. LIST OF PERMIT CODES" })).toBeNull();
    fireEvent.click(within(card).getByRole("button", { name: "Save what to read" }));
    await within(card).findByText("Saved. The next draft reads only the sections marked Read.");
    const sent = (calls.find((c) => c.key === "PUT /api/sources/s1/outline")?.body as { sections: SectionChoice[] }).sections;
    expect(sent.find((s) => s.key === "k1")).toEqual({ key: "k1", use: "include", stage_id: "st1" });
    expect(sent.find((s) => s.key === "k2")).toEqual({ key: "k2", use: "reference" });
  });

  it("explains what is missing instead of saving nothing to read", async () => {
    const { calls } = api();
    const card = await openCard();
    for (const s of SECTIONS) fireEvent.change(choice(card, s.title), { target: { value: "out" } });
    expect(within(card).getByRole("alert")).toHaveTextContent(
      "Mark at least one section Read, or use Read the whole document.",
    );
    expect(within(card).queryByRole("button", { name: "Save what to read" })).toBeNull();
    fireEvent.click(within(card).getByRole("button", { name: "Undo changes" }));
    expect(within(card).queryByRole("alert")).toBeNull();
    expect(calls.some((c) => c.key === "PUT /api/sources/s1/outline")).toBe(false);
  });

  it("marks a passage in a section left out as not read, not as uncited", async () => {
    api();
    await openCard();
    const viewer = await screen.findByRole("region", { name: "SOP_Section_04.pdf" });
    const passages = await within(viewer).findByRole("list", { name: "Passages" });
    expect(passages).toHaveTextContent("Not read: its section is marked Reference only or Leave out.");
    expect(within(passages).queryByText("Uncited")).toBeNull();
  });

  it("is not offered for an interview", async () => {
    fakeApi({
      "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
      "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
      "GET /api/engagements/e1/sources": () => ({
        body: [{ ...MANUAL, kind: "interview_transcript", filename: "interview.txt", format: "txt" }],
      }),
      "GET /api/engagements/e1/roles": () => ({ body: [] }),
      "GET /api/engagements/e1/redaction-terms": () => ({ body: [] }),
      "GET /api/sources/s1": () => ({ body: { ...MANUAL, kind: "interview_transcript", filename: "interview.txt" } }),
      "GET /api/sources/s1/segments": () => ({ body: { segments: [], total: 0, page: 1, pages: 1, coverage_pct: null } }),
      "GET /api/sources/s1/speakers": () => ({ body: [] }),
    });
    renderApp(PATH);
    fireEvent.click(await screen.findByRole("button", { name: "interview.txt" }));
    await screen.findByRole("region", { name: "interview.txt" });
    expect(screen.queryByRole("region", { name: "What to read in this document" })).toBeNull();
  });
});
