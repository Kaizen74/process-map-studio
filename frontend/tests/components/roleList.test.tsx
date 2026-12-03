import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Role } from "../../src/api/types";
import type { FamiliesPreview, RoleList } from "../../src/lib/roleList";
import { seriousViolations } from "../axe";
import { ENGAGEMENT, READINESS, fakeApi, renderApp } from "../renderApp";

// A role list per unit on Setup (PRD §3.21, R1d; DECISIONS 121).
afterEach(() => vi.unstubAllGlobals());

const PATH = "/engagements/e1/setup";

function role(id: string, name: string, lane: number, extra: Partial<Role> = {}): Role {
  return { id, engagement_id: "e1", name, aliases: [], is_system: false, lane_order: lane, family_ref: null, ...extra };
}

const PREVIEW: FamiliesPreview = {
  country: "Belmar",
  families: [
    { ref: "RF-01", name: "Load control", headcount: 2, titles: ["Load controller"], lane: null },
    { ref: "RF-02", name: "Ramp handling", headcount: 5, titles: ["Ramp agent"], lane: { role_id: "r2", name: "Ramp handling", how: "name" } },
    { ref: "RF-05", name: "Cargo acceptance", headcount: 0, titles: [], lane: null },
  ],
};

function api(start: Partial<RoleList> = {}) {
  let roles = [role("r1", "Captain", 1), role("r2", "Ramp handling", 2)];
  let list: RoleList = { lanes_from_list: false, families_linked: 0, phrases: [], ...start };
  return fakeApi({
    "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
    "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
    "GET /api/engagements/e1/roles": () => ({ body: roles }),
    "GET /api/engagements/e1/role-list": () => ({ body: list }),
    "PUT /api/engagements/e1/role-list": (body) => {
      list = { ...list, ...(body as object) };
      return { body: list };
    },
    "POST /api/engagements/e1/role-families/preview": () => ({ body: PREVIEW }),
    "POST /api/engagements/e1/role-families": (body) => {
      const refs = (body as { refs: string[] }).refs;
      roles = [
        role("r1", "Captain", 1),
        role("r2", "Ramp handling", 2, { family_ref: "RF-02", aliases: ["Ramp agent"] }),
        ...(refs.includes("RF-01") ? [role("r3", "Load control", 3, { family_ref: "RF-01" })] : []),
      ];
      list = { ...list, lanes_from_list: true, families_linked: refs.length };
      return { body: { roles, added: refs.includes("RF-01") ? 1 : 0, linked: 1 } };
    },
    "PUT /api/role-phrases/p1": (body) => {
      const b = body as { role_id: string | null; dismiss?: boolean };
      list = {
        ...list,
        phrases: b.dismiss ? [] : [{ id: "p1", phrase: "the captain", status: "mapped", role_id: b.role_id, waiting: 0 }],
        placed: b.dismiss ? null : 1,
      };
      if (!b.dismiss) roles = roles.map((r) => (r.id === b.role_id ? { ...r, aliases: ["the captain"] } : r));
      return { body: list };
    },
    "PATCH /api/roles/r1": (body) => {
      roles = roles.map((r) => (r.id === "r1" ? { ...r, ...(body as object) } : r));
      return { body: roles[0] };
    },
  });
}

const card = () => screen.getByRole("region", { name: "Role list" });

describe("Setup: role list", () => {
  it("switches lanes from the list only on and says what it does", async () => {
    const { calls } = api();
    const { container } = renderApp(PATH);
    const box = await within(await screen.findByRole("region", { name: "Role list" })).findByLabelText(
      "Lanes from this list only",
    );
    expect(within(card()).getByText("No lane is linked to a role family yet.")).toBeInTheDocument();
    fireEvent.click(box);
    expect(await within(card()).findByText(/A draft never adds a lane/)).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/engagements/e1/role-list")?.body).toEqual({ lanes_from_list: true });
    expect(await seriousViolations(container)).toEqual([]);
  });

  it("imports the role families Eric ticks from the Org Modeling file", async () => {
    const { calls } = api();
    renderApp(PATH);
    await screen.findByRole("region", { name: "Role list" });
    const file = new File([JSON.stringify({ format: "compass-return" })], "belmar_return.json", { type: "application/json" });
    fireEvent.change(await screen.findByTestId("families-file-input"), { target: { files: [file] } });
    const dialog = await screen.findByRole("dialog", { name: "Import role families" });
    expect(within(dialog).getByText(/for Belmar/)).toBeInTheDocument();
    // Families with people in the unit are ticked; an empty one isn't.
    expect(within(dialog).getByLabelText("RF-01 · Load control · 2 people · adds a lane")).toBeChecked();
    expect(within(dialog).getByLabelText("RF-02 · Ramp handling · 5 people · links Ramp handling")).toBeChecked();
    expect(within(dialog).getByLabelText("RF-05 · Cargo acceptance · 0 people · adds a lane")).not.toBeChecked();
    expect(within(dialog).getByText("Job titles: Ramp agent")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Import 2 families" }));
    expect(await screen.findByText(/Imported: 1 lane added, 1 linked. Lanes from this list only is on./)).toBeInTheDocument();
    expect(calls.find((c) => c.key === "POST /api/engagements/e1/role-families")?.body).toMatchObject({
      refs: ["RF-01", "RF-02"],
    });
    expect(await within(card()).findByText("2 lanes are linked to a role family.")).toBeInTheDocument();
  });

  it("keeps a job title with the lane it already names, and says so (DECISIONS 131)", async () => {
    const taken = [{ title: "Shift Supervisor", lane: "Shift supervisor" }];
    const api = fakeApi({
      "GET /api/engagements/e1": () => ({ body: ENGAGEMENT }),
      "GET /api/engagements/e1/readiness": () => ({ body: READINESS }),
      "GET /api/engagements/e1/roles": () => ({ body: [role("r1", "Shift supervisor", 1), role("r2", "Ramp handling", 2)] }),
      "GET /api/engagements/e1/role-list": () => ({ body: { lanes_from_list: false, families_linked: 0, phrases: [] } }),
      "POST /api/engagements/e1/role-families/preview": () => ({
        body: { ...PREVIEW, families: PREVIEW.families.map((f) => (f.ref === "RF-02" ? { ...f, taken } : f)) },
      }),
      "POST /api/engagements/e1/role-families": () => ({
        body: { roles: [], added: 1, linked: 1, taken, anchored: 1 },
      }),
    });
    renderApp(PATH);
    await screen.findByRole("region", { name: "Role list" });
    const file = new File([JSON.stringify({ format: "compass-return" })], "belmar_return.json", { type: "application/json" });
    fireEvent.change(await screen.findByTestId("families-file-input"), { target: { files: [file] } });
    const dialog = await screen.findByRole("dialog", { name: "Import role families" });
    expect(within(dialog).getByText(/“Shift Supervisor” stays with the Shift supervisor lane./)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Import 2 families" }));
    expect(
      await screen.findByText(
        "Imported: 1 lane added, 1 linked. Lanes from this list only is on. 1 lane takes its Compass role from Org Modeling. “Shift Supervisor” stays with the Shift supervisor lane.",
      ),
    ).toBeInTheDocument();
    expect(api.calls.some((c) => c.key === "POST /api/engagements/e1/role-families")).toBe(true);
  });

  it("refuses a file that isn't JSON in plain words", async () => {
    api();
    renderApp(PATH);
    await screen.findByRole("region", { name: "Role list" });
    const file = new File(["not json"], "notes.txt", { type: "text/plain" });
    fireEvent.change(await screen.findByTestId("families-file-input"), { target: { files: [file] } });
    expect(await within(card()).findByRole("alert")).toHaveTextContent(
      "That file isn't a JSON file. Download the unit's return file from Org Modeling and choose it here.",
    );
  });

  it("maps a phrase to a lane once, or dismisses it", async () => {
    const { calls } = api({
      lanes_from_list: true,
      phrases: [{ id: "p1", phrase: "the captain", status: "open", role_id: null, waiting: 1 }],
    });
    renderApp(PATH);
    const phrases = await within(await screen.findByRole("region", { name: "Role list" })).findByRole("region", {
      name: "Words to map to a lane",
    });
    expect(phrases).toHaveTextContent("“the captain” · 1 step waiting");
    expect(within(phrases).getByText("Choose a lane to map it.")).toBeInTheDocument();
    fireEvent.change(within(phrases).getByLabelText('Lane for "the captain"'), { target: { value: "r1" } });
    fireEvent.click(within(phrases).getByRole("button", { name: "Map" }));
    expect(await screen.findByText("Mapped. 1 step moved into the lane.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/role-phrases/p1")?.body).toEqual({ role_id: "r1" });
    expect(await within(card()).findByText(/Mapped: "the captain" to Captain/)).toBeInTheDocument();
  });

  it("saves a lane's role family code on the roles card", async () => {
    const { calls } = api();
    renderApp(PATH);
    const field = await screen.findByLabelText("Role family of Captain");
    const roles = screen.getByRole("region", { name: "Roles and lanes" });
    expect(within(roles).queryByRole("button", { name: "Save role family" })).toBeNull();
    fireEvent.change(field, { target: { value: "rf-07" } });
    fireEvent.click(within(roles).getAllByRole("button", { name: "Save role family" })[0] as HTMLElement);
    expect(await screen.findByText("Captain is role family RF-07.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PATCH /api/roles/r1")?.body).toEqual({ family_ref: "rf-07" });
  });
});
