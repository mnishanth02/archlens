import type { GraphData } from "@/types/graph";

interface HoverNode {
  id: string;
  x: number;
  y: number;
}

interface HoverLink {
  id: string;
  source: unknown;
  target: unknown;
  type?: string;
  status?: string;
  confidence?: string;
}

interface GraphTooltipProps {
  hoverNode: HoverNode | null;
  hoverLink: HoverLink | null;
  graphData: GraphData;
}

export function GraphTooltip({
  hoverNode,
  hoverLink,
  graphData,
}: GraphTooltipProps) {
  if (!hoverNode && !hoverLink) return null;

  if (hoverNode) {
    const node = graphData.nodes.find((n) => n.id === hoverNode.id);
    if (!node) return null;

    // graph2ScreenCoords returns canvas-local coords; the tooltip is absolutely
    // positioned inside the same container that holds the canvas, so use directly
    return (
      <div
        className="pointer-events-none absolute z-50 rounded-md border bg-popover px-3 py-1.5 text-xs text-popover-foreground shadow-md"
        style={{ left: hoverNode.x + 12, top: hoverNode.y - 10 }}
      >
        <p className="font-medium">{node.name}</p>
        <p className="text-muted-foreground">{node.type}</p>
      </div>
    );
  }

  if (hoverLink) {
    // After ForceGraph2D processes data, link.source/target mutate from string IDs to objects
    const sourceName =
      (hoverLink.source as { name?: string })?.name ??
      (typeof hoverLink.source === "string" ? hoverLink.source : "?");
    const targetName =
      (hoverLink.target as { name?: string })?.name ??
      (typeof hoverLink.target === "string" ? hoverLink.target : "?");

    return (
      <div className="pointer-events-none absolute bottom-14 left-1/2 z-50 -translate-x-1/2 rounded-md border bg-popover px-3 py-1.5 text-xs text-popover-foreground shadow-md">
        <p className="font-medium">
          {sourceName} → {targetName}
        </p>
        <p className="text-muted-foreground">
          {hoverLink.type ?? "edge"} · {hoverLink.status ?? ""} ·{" "}
          {hoverLink.confidence ?? ""}
        </p>
      </div>
    );
  }

  return null;
}
