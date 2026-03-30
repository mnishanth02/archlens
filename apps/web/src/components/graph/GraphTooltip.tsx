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
  containerRef: React.RefObject<HTMLDivElement | null>;
}

export function GraphTooltip({
  hoverNode,
  hoverLink,
  graphData,
  containerRef,
}: GraphTooltipProps) {
  if (!hoverNode && !hoverLink) return null;

  if (hoverNode) {
    const node = graphData.nodes.find((n) => n.id === hoverNode.id);
    if (!node) return null;

    // Offset relative to container
    const containerRect = containerRef.current?.getBoundingClientRect();
    const x = hoverNode.x - (containerRect?.left ?? 0);
    const y = hoverNode.y - (containerRect?.top ?? 0);

    return (
      <div
        className="pointer-events-none absolute z-50 rounded-md border bg-popover px-3 py-1.5 text-xs text-popover-foreground shadow-md"
        style={{ left: x + 12, top: y - 10 }}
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
