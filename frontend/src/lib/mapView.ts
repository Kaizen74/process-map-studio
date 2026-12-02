// The map viewer (R0, DECISIONS 117): zoom levels, where to scroll, and finding a step. Pure and
// unit-tested. None of it places anything on the map: positions come from the backend layout
// (constraint 20); this only works out how much of that drawing is in view.

import type { Graph, GraphElement, Layout, LayoutNode } from "./mapTypes";

/** "Fit width" never goes below this (PRD §5.5); "Whole map" goes as low as WHOLE_MIN. */
export const MIN_FIT = 0.5;
export const WHOLE_MIN = 0.1;
/** The zoom steps of the zoom out and zoom in buttons. */
export const ZOOM_STEPS = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 1, 1.25, 1.5] as const;
const MAX_ZOOM = 1.5;
/** The map's frame is at most this share of the window's height (map.css uses the same 70vh). */
export const FRAME_SHARE = 0.7;

export type ZoomMode = "fit" | "whole" | "full" | "custom";

export function fitWidth(frameWidth: number, canvasWidth: number): number {
  if (frameWidth <= 0 || canvasWidth <= 0) return 1;
  return Math.max(MIN_FIT, Math.min(1, frameWidth / canvasWidth));
}

/** The whole map in the frame, both ways, never larger than 100%. */
export function wholeMap(frameWidth: number, frameHeight: number, canvas: { w: number; h: number }): number {
  if (frameWidth <= 0 || frameHeight <= 0 || canvas.w <= 0 || canvas.h <= 0) return 1;
  return Math.max(WHOLE_MIN, Math.min(1, frameWidth / canvas.w, frameHeight / canvas.h));
}

/** The next zoom step out (-1) or in (+1) from the current scale. */
export function zoomStep(scale: number, direction: -1 | 1): number {
  if (direction === 1) return ZOOM_STEPS.find((s) => s > scale + 0.001) ?? MAX_ZOOM;
  const smaller = ZOOM_STEPS.filter((s) => s < scale - 0.001);
  return smaller[smaller.length - 1] ?? WHOLE_MIN;
}

export function percent(scale: number): string {
  return `${Math.round(scale * 100)}%`;
}

export interface Frame {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** Whether a node's box is wholly inside the part of the canvas in view. */
export function inView(node: Pick<LayoutNode, "x" | "y" | "w" | "h">, scale: number, frame: Frame): boolean {
  const left = node.x * scale;
  const top = node.y * scale;
  return (
    left >= frame.left &&
    top >= frame.top &&
    left + node.w * scale <= frame.left + frame.width &&
    top + node.h * scale <= frame.top + frame.height
  );
}

/** The scroll position that puts a point of the canvas in the middle of the frame. */
export function centreOn(x: number, y: number, scale: number, frame: Pick<Frame, "width" | "height">): {
  left: number;
  top: number;
} {
  return {
    left: Math.max(0, Math.round(x * scale - frame.width / 2)),
    top: Math.max(0, Math.round(y * scale - frame.height / 2)),
  };
}

const STEP_KINDS = new Set(["activity", "decision", "approval"]);

/** Steps whose name or code matches what was typed, codes first, at most `limit`. */
export function findSteps(graph: Graph, text: string, limit = 8): GraphElement[] {
  const wanted = text.trim().toLowerCase();
  if (!wanted) return [];
  const steps = graph.elements.filter((e) => STEP_KINDS.has(e.kind));
  const byCode = steps.filter((e) => (e.code ?? "").toLowerCase() === wanted);
  const byName = steps.filter((e) => !byCode.includes(e) && e.label.toLowerCase().includes(wanted));
  return [...byCode, ...byName].slice(0, limit);
}

/** The phase a step's folded box stands for, if the step is folded away. */
export function foldedPhaseOf(element: GraphElement | undefined, layout: Layout): string | null {
  if (!element?.phase_id) return null;
  return (layout.folded ?? []).some((f) => f.phase_id === element.phase_id) ? element.phase_id : null;
}
