import { ZoomIn, ZoomOut, Maximize2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

interface GraphToolbarProps {
  /** Ref to the container div that holds the ForceGraph2D instance */
  canvasContainerRef: React.RefObject<HTMLDivElement | null>;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function getFg(containerRef: React.RefObject<HTMLDivElement | null>): any {
  const el = containerRef.current?.querySelector("[data-testid='graph-canvas']");
  return (el as HTMLDivElement & { __fgRef?: unknown } | null)?.__fgRef ?? null;
}

export function GraphToolbar({ canvasContainerRef }: GraphToolbarProps) {
  const handleZoomIn = () => {
    const fg = getFg(canvasContainerRef);
    if (!fg) return;
    const currentZoom = fg.zoom();
    fg.zoom(currentZoom * 1.3, 200);
  };

  const handleZoomOut = () => {
    const fg = getFg(canvasContainerRef);
    if (!fg) return;
    const currentZoom = fg.zoom();
    fg.zoom(currentZoom / 1.3, 200);
  };

  const handleFit = () => {
    const fg = getFg(canvasContainerRef);
    fg?.zoomToFit(300, 50);
  };

  const handleReset = () => {
    const fg = getFg(canvasContainerRef);
    if (!fg) return;
    fg.centerAt(0, 0, 200);
    fg.zoom(1, 200);
  };

  return (
    <div className="flex items-center gap-1">
      <Tooltip>
        <TooltipTrigger asChild>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleZoomIn}>
            <ZoomIn className="h-4 w-4" />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Zoom In</TooltipContent>
      </Tooltip>

      <Tooltip>
        <TooltipTrigger asChild>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleZoomOut}>
            <ZoomOut className="h-4 w-4" />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Zoom Out</TooltipContent>
      </Tooltip>

      <Tooltip>
        <TooltipTrigger asChild>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleFit}>
            <Maximize2 className="h-4 w-4" />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Fit to View</TooltipContent>
      </Tooltip>

      <Tooltip>
        <TooltipTrigger asChild>
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={handleReset}>
            <RotateCcw className="h-4 w-4" />
          </Button>
        </TooltipTrigger>
        <TooltipContent>Reset View</TooltipContent>
      </Tooltip>
    </div>
  );
}
