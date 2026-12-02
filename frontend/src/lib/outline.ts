// What to read in a document (PRD §3.21, R1b; DECISIONS 119): shapes and plain words.

export type SectionUse = "include" | "reference" | "out";

export interface OutlineSection {
  /** A short ID of the section, never the heading itself. */
  key: string;
  title: string;
  kind: "front" | "section" | "appendix";
  page_from: number | null;
  page_to: number | null;
  passages: number;
  characters: number;
  flowchart: boolean;
  suggested: SectionUse;
  use: SectionUse;
  stage_id: string | null;
}

export interface OutlineTotals {
  sections: number;
  read: number;
  reference: number;
  out: number;
  pages: number;
  pages_read: number;
  characters: number;
  characters_read: number;
}

export interface SourceOutline {
  source_id: string;
  /** False until Eric saves a choice: the whole document is read. */
  chosen: boolean;
  sections: OutlineSection[];
  totals: OutlineTotals;
}

export interface SectionChoice {
  key: string;
  use: SectionUse;
  stage_id?: string | null;
}

export const SECTION_USES: readonly { value: SectionUse; label: string }[] = [
  { value: "include", label: "Read" },
  { value: "reference", label: "Reference only" },
  { value: "out", label: "Leave out" },
];

export function sectionUseWord(use: SectionUse): string {
  return SECTION_USES.find((u) => u.value === use)?.label ?? use;
}

export function pagesText(section: Pick<OutlineSection, "page_from" | "page_to">): string {
  const { page_from: from, page_to: to } = section;
  if (from === null || to === null) return "–";
  return from === to ? `p. ${from}` : `pp. ${from}–${to}`;
}

/** The share of the text read, as a whole percentage ("all" or "none" at the ends). */
export function shareText(read: number, total: number): string {
  if (total <= 0 || read >= total) return "all of the text";
  if (read <= 0) return "none of the text";
  return `about ${Math.max(1, Math.round((100 * read) / total))}% of the text`;
}

/** One line on what a draft will read, from the choices as they stand on screen. */
export function readingLine(sections: readonly OutlineSection[], uses: Readonly<Record<string, SectionUse>>): string {
  const read = sections.filter((s) => (uses[s.key] ?? s.use) === "include");
  const chars = sections.reduce((n, s) => n + s.characters, 0);
  const readChars = read.reduce((n, s) => n + s.characters, 0);
  const allPages = new Set<number>();
  const readPages = new Set<number>();
  for (const s of sections) {
    if (s.page_from === null || s.page_to === null) continue;
    for (let p = s.page_from; p <= s.page_to; p += 1) {
      allPages.add(p);
      if (read.includes(s)) readPages.add(p);
    }
  }
  const pages = allPages.size > 0 ? ` · pages: ${readPages.size} of ${allPages.size}` : "";
  return `Reading ${read.length} of ${sections.length} sections${pages} · ${shareText(readChars, chars)}`;
}
