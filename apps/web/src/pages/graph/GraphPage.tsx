import { useState, useCallback, useRef, useEffect } from "react";
import { Loader2, AlertCircle, PanelLeftClose, PanelLeft, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GraphCanvas } from "@/components/graph/GraphCanvas";
import { GraphSearch } from "@/components/graph/GraphSearch";
import { GraphFilters } from "@/components/graph/GraphFilters";
import { GraphLegend } from "@/components/graph/GraphLegend";
import { GraphTooltip } from "@/components/graph/GraphTooltip";
import { GraphToolbar } from "@/components/graph/GraphToolbar";
import { NodeDetailPanel } from "@/components/panels/NodeDetailPanel";
import { EdgeDetailPanel } from "@/components/panels/EdgeDetailPanel";
import { ExportModal } from "@/components/common/ExportModal";
import {
  useNodeSearch,
  useGraphFilters,
  useSubgraph,
  useExpandNode,
  useGraphSelection,
} from "@/features/graph/hooks";

export function GraphPage() {
  const [showFilters, setShowFilters] = useState(true);
  const [showExport, setShowExport] = useState(false);
  const canvasAreaRef = useRef<HTMLDivElement>(null);
  const expandedIdsRef = useRef<Set<string>>(new Set());

  // Search
  const { rawQuery, setRawQuery, results, isLoading: searchLoading } =
    useNodeSearch();

  // Filters
  const { filters, queryParams, updateFilter, reset: resetFilters } =
    useGraphFilters();

  // Subgraph data
  const {
    graphData,
    updateGraphData,
    isLoading: graphLoading,
    isError,
    error,
    refetch,
  } = useSubgraph(queryParams, expandedIdsRef);

  // Expand-on-demand
  const { expand, isExpanding, resetExpanded } = useExpandNode(
    updateGraphData,
    filters,
    expandedIdsRef,
  );

  // FIX: Reset expanded nodes when subgraph query params change
  // Use JSON-stringified key for stable comparison (queryParams is a new object each render)
  const queryParamsKey = JSON.stringify(queryParams);
  useEffect(() => {
    resetExpanded();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queryParamsKey]);

  // Selection + hover
  const { selection, selectNode, selectEdge, clearSelection } =
    useGraphSelection();

  const [hoverNode, setHoverNode] = useState<{
    id: string;
    x: number;
    y: number;
  } | null>(null);
  const [hoverLink, setHoverLink] = useState<{
    id: string;
    source: unknown;
    target: unknown;
    type?: string;
    status?: string;
    confidence?: string;
  } | null>(null);

  // Search selection handler - sets root node
  const handleSearchSelect = useCallback(
    (nodeId: string) => {
      updateFilter("rootNodeId", nodeId);
    },
    [updateFilter],
  );

  const handleNodeClick = useCallback(
    (nodeId: string) => {
      selectNode(nodeId);
    },
    [selectNode],
  );

  const handleNodeDoubleClick = useCallback(
    (nodeId: string) => {
      expand(nodeId);
    },
    [expand],
  );

  const handleLinkClick = useCallback(
    (linkId: string) => {
      selectEdge(linkId);
    },
    [selectEdge],
  );

  const handleHoverNode = useCallback(
    (node: { id: string; x: number; y: number } | null) => {
      setHoverNode(node);
    },
    [],
  );

  const handleHoverLink = useCallback(
    (link: { id: string; source: unknown; target: unknown } | null) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      setHoverLink(link as any);
    },
    [],
  );

  const hasRootOrQuery = !!(queryParams.root_node_id || queryParams.q);
  const isEmpty = hasRootOrQuery && !graphLoading && graphData.nodes.length === 0;

  return (
    <div className="flex h-full flex-col">
      {/* ── Top bar: search + filter toggle ─────────────────── */}
      <div className="flex items-center gap-2 border-b px-3 py-2">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 shrink-0"
          onClick={() => setShowFilters((s) => !s)}
          aria-label={showFilters ? "Hide filters" : "Show filters"}
        >
          {showFilters ? (
            <PanelLeftClose className="h-4 w-4" />
          ) : (
            <PanelLeft className="h-4 w-4" />
          )}
        </Button>

        <GraphSearch
          rawQuery={rawQuery}
          onQueryChange={setRawQuery}
          results={results}
          isLoading={searchLoading}
          onSelect={handleSearchSelect}
        />

        {(graphLoading || isExpanding) && (
          <Loader2 className="ml-auto h-4 w-4 animate-spin text-muted-foreground" />
        )}
      </div>

      {/* ── Main area: sidebar + canvas ─────────────────────── */}
      <div className="relative flex flex-1 overflow-hidden" ref={canvasAreaRef}>
        {showFilters && (
          <GraphFilters
            filters={filters}
            onUpdateFilter={updateFilter}
            onReset={resetFilters}
          />
        )}

        <div className="relative flex-1">
          {/* Empty state */}
          {!hasRootOrQuery && (
            <div className="flex h-full items-center justify-center text-muted-foreground">
              <p>Search for a node to begin exploring the graph.</p>
            </div>
          )}

          {/* Error state */}
          {isError && (
            <div className="flex h-full flex-col items-center justify-center gap-2 text-destructive">
              <AlertCircle className="h-8 w-8" />
              <p className="text-sm">
                Failed to load graph
                {error instanceof Error ? `: ${error.message}` : ""}
              </p>
              <Button variant="outline" size="sm" onClick={() => refetch()}>
                Retry
              </Button>
            </div>
          )}

          {/* Empty result */}
          {isEmpty && !isError && (
            <div className="flex h-full items-center justify-center text-muted-foreground">
              <p>No nodes found for this query. Try adjusting filters.</p>
            </div>
          )}

          {/* Canvas */}
          {hasRootOrQuery && !isError && graphData.nodes.length > 0 && (
            <GraphCanvas
              data={graphData}
              selection={selection}
              onNodeClick={handleNodeClick}
              onNodeDoubleClick={handleNodeDoubleClick}
              onLinkClick={handleLinkClick}
              onHoverNode={handleHoverNode}
              onHoverLink={handleHoverLink}
            />
          )}

          {/* Tooltip overlay */}
          <GraphTooltip
            hoverNode={hoverNode}
            hoverLink={hoverLink}
            graphData={graphData}
          />
        </div>
      </div>

      {/* ── Bottom bar: legend + toolbar ─────────────────────── */}
      <div className="flex items-center justify-between">
        <GraphLegend />
        <div className="flex shrink-0 items-center gap-1 px-2">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 gap-1 text-xs"
            onClick={() => setShowExport(true)}
          >
            <Download className="h-3.5 w-3.5" />
            Export
          </Button>
          <GraphToolbar canvasContainerRef={canvasAreaRef} />
        </div>
      </div>

      {/* ── Detail panels ─────────────────────────────────────── */}
      <NodeDetailPanel
        nodeId={selection?.kind === "node" ? selection.nodeId : null}
        onClose={clearSelection}
        onNavigate={selectNode}
      />
      <EdgeDetailPanel
        edgeId={selection?.kind === "edge" ? selection.edgeId : null}
        onClose={clearSelection}
      />
      <ExportModal
        open={showExport}
        onOpenChange={setShowExport}
        currentFilters={queryParams}
      />
    </div>
  );
}
