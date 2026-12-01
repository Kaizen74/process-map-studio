import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { API_KEY_MESSAGE, OWNER_NAME_MESSAGE } from "../../src/lib/validation";
import { seriousViolations } from "../axe";
import { SETTINGS, fakeApi, renderApp, type Handler } from "../renderApp";

const KEY = "sk-" + "ant-" + "api03-" + "Pr1v4te".repeat(6) + "Zq9x";

const MODELS = {
  models: [
    { id: "claude-opus-5-5", display_name: "Claude Opus 5.5", pdf_input: true, structured_outputs: true,
      effort_levels: ["low", "medium", "high", "xhigh", "max"] },
    { id: "claude-lite-1", display_name: "Claude Lite 1", pdf_input: true, structured_outputs: true,
      effort_levels: ["low", "medium"] },
  ],
  from_anthropic: true,
  message: "",
};

const NO_USAGE = { items: [], totals: { calls: 0, input_tokens: 0, output_tokens: 0 } };
const USAGE = {
  items: [
    { id: "a2", created_at: "2026-09-26T10:05:00+00:00", job_id: "j1", stage_id: "S1_extract_interview",
      prompt_version: "1", model: "claude-opus-5-5", input_tokens: 15120, output_tokens: 830,
      duration_ms: 14200, status: "ok" },
    { id: "a1", created_at: "2026-09-26T10:04:00+00:00", job_id: "j1", stage_id: "R_repair",
      prompt_version: "1", model: "claude-opus-5-5", input_tokens: 900, output_tokens: 120,
      duration_ms: 850, status: "error" },
  ],
  totals: { calls: 60, input_tokens: 1234567, output_tokens: 9800 },
};

function backend(overrides: Record<string, Handler> = {}) {
  let settings = { ...SETTINGS };
  return fakeApi({
    "GET /api/settings": () => ({ body: settings }),
    "GET /api/settings/models": () => ({ body: MODELS }),
    "GET /api/health": () => ({ body: { status: "ok", app_version: "0.1.0", prd_version: "1.5" } }),
    "GET /api/settings/usage": () => ({ body: NO_USAGE }),
    "PUT /api/settings/profile": (body) => {
      settings = { ...settings, owner_name: (body as { owner_name: string }).owner_name };
      return { body: settings };
    },
    "PUT /api/settings/key": () => {
      settings = { ...settings, key_set: true, key_last4: "Zq9x" };
      return { body: settings };
    },
    "PUT /api/settings/model": (body) => {
      const b = body as { model: string; effort: string; verifier_enabled: boolean };
      settings = { ...settings, model: b.model, effort: b.effort, verifier_enabled: b.verifier_enabled };
      return { body: settings };
    },
    ...overrides,
  });
}

async function openSettings() {
  renderApp("/settings");
  // Wait for the loaded cards, not the loading placeholders (which share the card titles).
  await screen.findByText(/No key saved yet\.|Saved key/);
}

afterEach(() => vi.unstubAllGlobals());

describe("Settings: your name", () => {
  it("saves a valid name and confirms with a toast", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Your name" });
    const input = within(card).getByLabelText("Your name");
    fireEvent.change(input, { target: { value: "  Eric Yim " } });
    fireEvent.click(within(card).getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Your name was saved.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/settings/profile")?.body).toEqual({ owner_name: "Eric Yim" });
    expect(input).toHaveValue("Eric Yim");
  });

  it("refuses an empty name before sending anything, with the message under the field", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Your name" });
    const input = within(card).getByLabelText("Your name");
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.click(within(card).getByRole("button", { name: "Save name" }));
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription(OWNER_NAME_MESSAGE);
    expect(calls.some((c) => c.key === "PUT /api/settings/profile")).toBe(false);
  });

  it("shows the server's message if saving fails", async () => {
    backend({
      "PUT /api/settings/profile": () => ({
        status: 500,
        body: { error: { code: "IO", message: "Your settings couldn't be saved.", details: {} } },
      }),
    });
    await openSettings();
    const card = screen.getByRole("region", { name: "Your name" });
    fireEvent.click(within(card).getByRole("button", { name: "Save name" }));
    expect(await within(card).findByText("Your settings couldn't be saved.")).toBeInTheDocument();
  });
});

describe("Settings: Claude connection", () => {
  it("saves the key, clears the field and shows only the last 4 characters", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Claude connection" });
    expect(card).toHaveTextContent("No key saved yet.");
    const input = within(card).getByLabelText("Claude API key");
    expect(input).toHaveAttribute("type", "password");
    fireEvent.change(input, { target: { value: KEY } });
    fireEvent.click(within(card).getByRole("button", { name: "Save key" }));
    expect(await screen.findByText(/Your API key was saved/)).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/settings/key")?.body).toEqual({ anthropic_api_key: KEY });
    await waitFor(() => expect(card).toHaveTextContent("ending in Zq9x"));
    expect(within(card).getByLabelText("Replace the API key")).toHaveValue("");
    expect(document.body.innerHTML).not.toContain(KEY);
    expect(document.body.innerHTML).not.toContain(KEY.slice(0, 20));
  });

  it("refuses something that isn't a key before sending it", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Claude connection" });
    fireEvent.change(within(card).getByLabelText("Claude API key"), { target: { value: "hello" } });
    fireEvent.click(within(card).getByRole("button", { name: "Save key" }));
    expect(within(card).getByText(API_KEY_MESSAGE)).toBeInTheDocument();
    expect(calls.some((c) => c.key === "PUT /api/settings/key")).toBe(false);
  });

  it("lists pass and fail for each check after Test connection", async () => {
    backend({
      "POST /api/settings/test-connection": () => ({
        body: {
          key_valid: true,
          model_available: true,
          capabilities: { pdf_input: true, structured_outputs: false },
          message: "Connected. Your key works and claude-opus-5-5 is available.",
        },
      }),
    });
    await openSettings();
    fireEvent.click(screen.getByRole("button", { name: "Test connection" }));
    const results = await screen.findByRole("group", { name: "Connection test results" });
    expect(results).toHaveTextContent("Connected. Your key works");
    const row = (label: string) => within(results).getByText(label).closest("li") as HTMLElement;
    expect(row("Key valid")).toHaveTextContent("Pass");
    expect(row("Model available")).toHaveTextContent("Pass");
    expect(row("PDF input")).toHaveTextContent("Yes");
    expect(row("Structured outputs")).toHaveTextContent("No");
  });

  it("shows the rejected-key message and marks later checks as not checked", async () => {
    backend({
      "POST /api/settings/test-connection": () => ({
        body: {
          key_valid: false,
          model_available: false,
          capabilities: { pdf_input: false, structured_outputs: false },
          message: "Your API key was rejected. Copy it again from the Claude Console and paste it here.",
        },
      }),
    });
    await openSettings();
    fireEvent.click(screen.getByRole("button", { name: "Test connection" }));
    const results = await screen.findByRole("group", { name: "Connection test results" });
    expect(results).toHaveTextContent("Your API key was rejected");
    expect(within(results).getByText("Key valid").closest("li")).toHaveTextContent("Fail");
    expect(within(results).getAllByText("Not checked")).toHaveLength(3);
  });

  it("shows an error with Copy details when Anthropic is busy", async () => {
    backend({
      "POST /api/settings/test-connection": () => ({
        status: 503,
        body: {
          error: {
            code: "AI_RATE_LIMIT",
            message: "Anthropic is busy right now, so the check couldn't finish. Try again in a minute.",
            details: { request_id: "abc123" },
          },
        },
      }),
    });
    await openSettings();
    fireEvent.click(screen.getByRole("button", { name: "Test connection" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Try again in a minute");
    expect(within(alert).getByRole("button", { name: "Copy details" })).toBeInTheDocument();
  });
});

describe("Settings: model", () => {
  it("offers only the effort levels the chosen model supports and saves the choice", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Model" });
    const model = await within(card).findByLabelText("Drafting model");
    const effort = within(card).getByLabelText("Effort");
    expect(within(effort).getAllByRole("option")).toHaveLength(5);
    fireEvent.change(model, { target: { value: "claude-lite-1" } });
    expect(within(effort).getAllByRole("option").map((o) => o.textContent)).toEqual(["Low", "Medium"]);
    expect(effort).toHaveValue("medium");
    fireEvent.click(within(card).getByRole("checkbox", { name: "Independent verifier" }));
    expect(within(card).getByText(/The verifier is off/)).toBeInTheDocument();
    fireEvent.click(within(card).getByRole("button", { name: "Save model settings" }));
    expect(await screen.findByText("Model settings saved.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/settings/model")?.body).toEqual({
      model: "claude-lite-1",
      effort: "medium",
      verifier_enabled: false,
      reading_model: "", // R2a: no reading model set in this test's settings: the drafting model
    });
  });

  it("chooses a reading model, or reads with the drafting model (R2a)", async () => {
    const { calls } = backend();
    await openSettings();
    const card = screen.getByRole("region", { name: "Model" });
    const reading = await within(card).findByLabelText("Reading model");
    expect(reading).toHaveValue("");
    expect(within(reading).getByRole("option", { name: "Same as the drafting model" })).toBeInTheDocument();
    fireEvent.change(reading, { target: { value: "claude-lite-1" } });
    fireEvent.click(within(card).getByRole("button", { name: "Save model settings" }));
    expect(await screen.findByText("Model settings saved.")).toBeInTheDocument();
    expect(calls.find((c) => c.key === "PUT /api/settings/model")?.body).toMatchObject({ reading_model: "claude-lite-1" });
  });

  it("explains when the list isn't from Anthropic yet", async () => {
    backend({
      "GET /api/settings/models": () => ({
        body: { ...MODELS, models: MODELS.models.slice(0, 1), from_anthropic: false,
                message: "Add your Claude API key to see every model available to you." },
      }),
    });
    await openSettings();
    expect(await screen.findByText(/Add your Claude API key to see every model/)).toBeInTheDocument();
  });
});

describe("Settings: page states", () => {
  it("shows the versions in About", async () => {
    backend();
    await openSettings();
    const about = screen.getByRole("region", { name: "About" });
    await waitFor(() => expect(about).toHaveTextContent("0.1.0"));
    expect(about).toHaveTextContent("1.5");
  });

  it("shows a plain error when settings can't load", async () => {
    backend({
      "GET /api/settings": () => ({
        status: 500,
        body: { error: { code: "IO", message: "Your settings couldn't be read.", details: {} } },
      }),
    });
    renderApp("/settings");
    expect(await screen.findByRole("alert")).toHaveTextContent("Your settings couldn't be loaded");
  });

  it("has no serious or critical accessibility violations, with results shown", async () => {
    backend({
      "POST /api/settings/test-connection": () => ({
        body: { key_valid: true, model_available: true,
                capabilities: { pdf_input: true, structured_outputs: true }, message: "Connected." },
      }),
    });
    const { container } = renderApp("/settings");
    await screen.findByText(/No key saved yet\./);
    await screen.findByLabelText("Effort");
    fireEvent.click(screen.getByRole("button", { name: "Test connection" }));
    await screen.findByRole("group", { name: "Connection test results" });
    expect(await seriousViolations(container)).toEqual([]);
  });
});

describe("Settings: AI usage", () => {
  it("says there is nothing yet before the first draft", async () => {
    backend();
    await openSettings();
    const card = await screen.findByRole("region", { name: "AI usage" });
    expect(await within(card).findByText(/No AI calls yet/)).toBeInTheDocument();
  });

  it("lists each call in plain words with the all-time totals", async () => {
    backend({ "GET /api/settings/usage": () => ({ body: USAGE }) });
    await openSettings();
    const card = await screen.findByRole("region", { name: "AI usage" });
    const table = await within(card).findByRole("table");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("Extracting steps (interview)");
    expect(rows[1]).toHaveTextContent("15,120");
    expect(rows[1]).toHaveTextContent("14.2 s");
    expect(rows[1]).toHaveTextContent("OK");
    expect(rows[2]).toHaveTextContent("Fixing an answer's format");
    expect(rows[2]).toHaveTextContent("850 ms");
    expect(rows[2]).toHaveTextContent("Failed");
    expect(within(card).getByText(/All time: 60 calls/)).toHaveTextContent("1,234,567 input tokens");
    expect(within(card).getByText("Showing the 2 most recent calls.")).toBeInTheDocument();
  });

  it("shows the tokens read from the prompt cache (R2a)", async () => {
    const cached = {
      items: [{ ...USAGE.items[0], cache_read_tokens: 4100, cache_write_tokens: 0 }],
      totals: { ...USAGE.totals, calls: 1, cache_read_tokens: 32000, cache_write_tokens: 4100 },
    };
    backend({ "GET /api/settings/usage": () => ({ body: cached }) });
    await openSettings();
    const card = await screen.findByRole("region", { name: "AI usage" });
    const table = await within(card).findByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Cached tokens" })).toBeInTheDocument();
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("4,100");
    expect(within(card).getByText(/All time: 1 call/)).toHaveTextContent("32,000 read from the cache");
  });

  it("explains when usage can't be loaded", async () => {
    backend({
      "GET /api/settings/usage": () => ({
        status: 500,
        body: { error: { code: "IO", message: "The database couldn't be read.", details: {} } },
      }),
    });
    await openSettings();
    expect(await screen.findByText("AI usage couldn't be loaded")).toBeInTheDocument();
  });

  it("has no serious or critical accessibility violations with usage shown", async () => {
    backend({ "GET /api/settings/usage": () => ({ body: USAGE }) });
    const { container } = renderApp("/settings");
    await screen.findByRole("table");
    expect(await seriousViolations(container)).toEqual([]);
  });
});
