import type { MouseEvent } from "react";
import type { Frame } from "../../lib/mapView";
import type { Layout } from "../../lib/mapTypes";
import "./map.css";

/** The minimap's size in pixels, at most (R0, DECISIONS 117). */
const MAX_W = 180;
const MAX_H = 110;

export interface MapMinimapProps {
  layout: Layout;
  /** The map's current scale (1 = 100%). */
  scale: number;
  /** The part of the scaled map in view, in screen pixels from its top-left. */
  frame: Frame;
  /** A point of the canvas (unscaled) to bring to the middle of the frame. */
  onJump: (x: number, y: number) => void;
}

/**
 * The whole map in miniature, with the part in view outlined; click to jump there (R0). It is a
 * pointer aid only: the frame itself scrolls with the keyboard and steps can be found by name, so
 * it is hidden from assistive technology. Positions are the backend's, only scaled down.
 */
export function MapMinimap({ layout, scale, frame, onJump }: MapMinimapProps) {
  const { w, h } = layout.canvas;
  if (w <= 0 || h <= 0) return null;
  const mini = Math.min(MAX_W / w, MAX_H / h);
  const box = { width: Math.round(w * mini), height: Math.round(h * mini) };
  const seen = {
    left: (frame.left / scale) * mini,
    top: (frame.top / scale) * mini,
    width: Math.min(box.width, (frame.width / scale) * mini),
    height: Math.min(box.height, (frame.height / scale) * mini),
  };

  function jump(event: MouseEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    onJump((event.clientX - rect.left) / mini, (event.clientY - rect.top) / mini);
  }

  return (
    <div className="map-minimap" style={box} aria-hidden="true" onClick={jump} data-testid="map-minimap">
      {layout.lanes.map((lane, i) => (
        <span
          key={lane.role_id || `lane-${i}`}
          className={i % 2 === 0 ? "map-minimap__lane" : "map-minimap__lane map-minimap__lane--even"}
          style={{ top: lane.y * mini, height: Math.max(1, lane.h * mini) }}
        />
      ))}
      {layout.nodes.map((node) => (
        <span
          key={node.id}
          className="map-minimap__node"
          style={{
            left: node.x * mini,
            top: node.y * mini,
            width: Math.max(2, node.w * mini),
            height: Math.max(2, node.h * mini),
          }}
        />
      ))}
      <span className="map-minimap__frame" style={seen} />
    </div>
  );
}
