import {
  NODE_COLORS,
  LINK_STATUS_COLORS,
  NODE_SHAPES,
} from "@/lib/graph-transform";
import type { NodeType, EdgeStatus } from "@/types";

const NODE_TYPE_ENTRIES = (
  Object.entries(NODE_COLORS) as [NodeType, string][]
);
const STATUS_ENTRIES = (
  Object.entries(LINK_STATUS_COLORS) as [EdgeStatus, string][]
);

/** Small inline SVG shape for the legend */
function ShapeIcon({
  type,
  color,
}: {
  type: NodeType;
  color: string;
}) {
  const shape = NODE_SHAPES[type];
  const size = 14;
  const half = size / 2;

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className="inline-block"
    >
      {shape === "circle" && (
        <circle cx={half} cy={half} r={half - 1} fill={color} />
      )}
      {shape === "square" && (
        <rect x={1} y={1} width={size - 2} height={size - 2} fill={color} />
      )}
      {shape === "diamond" && (
        <polygon
          points={`${half},1 ${size - 1},${half} ${half},${size - 1} 1,${half}`}
          fill={color}
        />
      )}
      {shape === "triangle" && (
        <polygon
          points={`${half},1 ${size - 1},${size - 2} 1,${size - 2}`}
          fill={color}
        />
      )}
      {shape === "pentagon" && (
        <polygon
          points={(() => {
            const pts: string[] = [];
            const a = (2 * Math.PI) / 5;
            for (let i = 0; i < 5; i++) {
              const angle = a * i - Math.PI / 2;
              pts.push(
                `${half + (half - 1) * Math.cos(angle)},${half + (half - 1) * Math.sin(angle)}`,
              );
            }
            return pts.join(" ");
          })()}
          fill={color}
        />
      )}
      {shape === "hexagon" && (
        <polygon
          points={(() => {
            const pts: string[] = [];
            const a = (2 * Math.PI) / 6;
            for (let i = 0; i < 6; i++) {
              const angle = a * i;
              pts.push(
                `${half + (half - 1) * Math.cos(angle)},${half + (half - 1) * Math.sin(angle)}`,
              );
            }
            return pts.join(" ");
          })()}
          fill={color}
        />
      )}
    </svg>
  );
}

export function GraphLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
      {/* Node types */}
      {NODE_TYPE_ENTRIES.map(([type, color]) => (
        <span key={type} className="flex items-center gap-1">
          <ShapeIcon type={type} color={color} />
          {type}
        </span>
      ))}

      <span className="text-border">|</span>

      {/* Edge statuses */}
      {STATUS_ENTRIES.map(([status, color]) => (
        <span key={status} className="flex items-center gap-1">
          <svg width={20} height={6} className="inline-block">
            <line
              x1={0}
              y1={3}
              x2={20}
              y2={3}
              stroke={color}
              strokeWidth={2}
            />
          </svg>
          {status}
        </span>
      ))}

      <span className="text-border">|</span>

      {/* Confidence line styles */}
      <span className="flex items-center gap-1">
        <svg width={20} height={6} className="inline-block">
          <line
            x1={0}
            y1={3}
            x2={20}
            y2={3}
            stroke="#6b7280"
            strokeWidth={1.5}
          />
        </svg>
        high/med
      </span>
      <span className="flex items-center gap-1">
        <svg width={20} height={6} className="inline-block">
          <line
            x1={0}
            y1={3}
            x2={20}
            y2={3}
            stroke="#6b7280"
            strokeWidth={0.5}
            strokeDasharray="4 4"
          />
        </svg>
        low
      </span>
    </div>
  );
}
