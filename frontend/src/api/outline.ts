// API_CONTRACT.md → What to read in a document (R1b; DECISIONS 119).
import type { SectionChoice, SourceOutline } from "../lib/outline";
import { request } from "./request";

const enc = encodeURIComponent;

export const getOutline = (sourceId: string) => request<SourceOutline>(`/sources/${enc(sourceId)}/outline`);
export const saveOutline = (sourceId: string, sections: SectionChoice[]) =>
  request<SourceOutline>(`/sources/${enc(sourceId)}/outline`, { method: "PUT", body: { sections } });
