import { useRef, useCallback, useEffect, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import {
  drawNodeShape,
  getNodeColor,
  NODE_SHAPES,
} from "@/lib/graph-transform";
import type { GraphData, GraphSelection } from "@/types/graph";
import type { NodeType } from "@/types";

interface GraphCanvasProps {
  data: GraphData;
  selection: GraphSelection;
  onNodeClick: (nodeId: string) => void;
  onNodeDoubleClick: (nodeId: string) => void;
  onLinkClick: (linkId: string) => void;
  onHoverNode: (
    node: { id: string; x: number; y: number } | null,
    event?: MouseEvent,
  ) => void;
  onHoverLink: (
    link: { id: string; source: unknown; target: unknown } | null,
    event?: MouseEvent,
  ) => void;
}

// eslint-disable-next-line react/display-name
export function GraphCanvas({
  data,
  selection,
  onNodeClick,
  onNodeDoubleClick,
  onLinkClick,
  onHoverNode,
  onHoverLink,
}: GraphCanvasProps) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const fgRef = useRef<any>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [dimensions, setDimensions] = useState({ width: 800, height: 600 });
  const clickTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Expose fgRef for parent via data attribute
  useEffect(() => {
    const el = containerRef.current;
    if (el && fgRef.current) {
      // Store ref for GraphToolbar access
      (el as HTMLDivElement & { __fgRef?: unknown }).__fgRef = fgRef.current;
    }
  });

  // ResizeObserver for responsive canvas sizing
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const observer = new ResizeObserver((entries) => {
      const { width, height } = entries[0].contentRect;
      setDimensions({ width: Math.floor(width), height: Math.floor(height) });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // zoomToFit after data changes
  useEffect(() => {
    if (data.nodes.length > 0 && fgRef.current) {
      const timer = setTimeout(() => fgRef.current?.zoomToFit(300, 50), 300);
      return () => clearTimeout(timer);
    }
  }, [data]);

  // Single-click vs double-click disambiguation (300ms)
  // FIX: Clear timer on unmount to prevent ghost selection
  useEffect(() => {
    return () => {
      if (clickTimerRef.current) clearTimeout(clickTimerRef.current);
    };
  }, []);

  const handleNodeClick = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (node: any) => {
      if (clickTimerRef.current) {
        clearTimeout(clickTimerRef.current);
        clickTimerRef.current = null;
        onNodeDoubleClick(node.id);
      } else {
        clickTimerRef.current = setTimeout(() => {
          clickTimerRef.current = null;
          onNodeClick(node.id);
        }, 300);
      }
    },
    [onNodeClick, onNodeDoubleClick],
  );

  const handleLinkClick = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (link: any) => {
      onLinkClick(link.id);
    },
    [onLinkClick],
  );

  const handleNodeHover = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (node: any, _prevNode: any) => {
      if (!node) {
        onHoverNode(null);
        return;
      }
      // ERRATA E2: Use graph2ScreenCoords for tooltip positioning, not raw node.x/y
      if (fgRef.current && node.x !== undefined && node.y !== undefined) {
        const screenCoords = fgRef.current.graph2ScreenCoords(
          node.x,
          node.y,
        );
        onHoverNode({
          id: node.id,
          x: screenCoords.x,
          y: screenCoords.y,
        });
      }
    },
    [onHoverNode],
  );

  const handleLinkHover = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (link: any) => {
      if (!link) {
        onHoverLink(null);
        return;
      }
      onHoverLink(link);
    },
    [onHoverLink],
  );

  // Custom node renderer with shapes
  const nodeCanvasObject = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
      const size = 6;
      const type = node.type as NodeType;
      const shape = NODE_SHAPES[type] ?? "circle";
      const color = (node.color as string) ?? getNodeColor(type);

      // Selection ring
      if (selection?.kind === "node" && selection.nodeId === node.id) {
        ctx.strokeStyle = "#2563eb";
        ctx.lineWidth = 2 / globalScale;
        ctx.beginPath();
        ctx.arc(node.x, node.y, size + 3, 0, 2 * Math.PI);
        ctx.stroke();
      }

      drawNodeShape(ctx, node.x, node.y, size, shape, color);

      // Labels only when zoomed in enough
      if (globalScale >= 0.8) {
        ctx.font = `${11 / globalScale}px sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillStyle = "#374151";
        ctx.fillText(node.name ?? "", node.x, node.y + size + 2);
      }
    },
    [selection],
  );

  // Custom link renderer with confidence-based styling
  const linkCanvasObject = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (link: any, ctx: CanvasRenderingContext2D) => {
      const start = link.source;
      const end = link.target;
      if (!start || !end || typeof start.x !== "number") return;

      ctx.strokeStyle = (link.color as string) ?? "#9ca3af";
      ctx.lineWidth = link.confidence === "low" ? 0.5 : 1.5;

      if (link.confidence === "low") {
        ctx.setLineDash([4, 4]);
      } else {
        ctx.setLineDash([]);
      }

      ctx.beginPath();
      ctx.moveTo(start.x, start.y);
      ctx.lineTo(end.x, end.y);
      ctx.stroke();
      ctx.setLineDash([]);
    },
    [],
  );

  return (
    <div ref={containerRef} className="h-full w-full" data-testid="graph-canvas">
      <ForceGraph2D
        ref={fgRef}
        graphData={data}
        width={dimensions.width}
        height={dimensions.height}
        nodeCanvasObject={nodeCanvasObject}
        linkCanvasObject={linkCanvasObject}
        onNodeClick={handleNodeClick}
        onLinkClick={handleLinkClick}
        onNodeHover={handleNodeHover}
        onLinkHover={handleLinkHover}
        cooldownTime={200}
        nodeId="id"
        linkSource="source"
        linkTarget="target"
      />
    </div>
  );
}
