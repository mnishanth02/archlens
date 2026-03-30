# Phase 2 – Stream D: Detail Panels, Curation Flow & Export

> **Status**: Ready for implementation  
> **Depends on**: Phase 1 complete, Phase 2 Stream C (graph visualization)  
> **Files touched**: 13 new frontend files + 3 test files

---

## 0. Overview & Scope

### What This Stream Delivers

**Node Detail Panel**
- Right-side Sheet that opens when a graph node is clicked
- Displays: node name, type, repo, metadata, aliases, neighbor list
- Clicking a neighbor navigates the graph to that node

**Edge Detail Panel**
- Right-side Sheet that opens when a graph edge is clicked
- Displays: source→target, type, confidence, status, evidence accordion
- Curation controls: confirm/reject with optional note

**Curation Flow**
- Users can confirm or reject discovered edges
- PATCH `/api/v1/edges/{id}` with status + optional note
- `curated_by` is set server-side from auth token (never sent from frontend)
- Confirmed/rejected edges survive rescans
- Optimistic update: UI updates immediately, rollback on error

**Export Modal**
- Triggered from graph toolbar or page-level button
- Export scope: nodes, edges, or full subgraph
- Format: CSV or JSON
- Respects current graph filters
- Triggers browser file download

### Prerequisites

| Prerequisite | Source | Status |
|---|---|---|
| Backend `/api/v1/nodes/{id}` endpoint | Phase 1 Stream C | ✅ Complete |
| Backend `/api/v1/edges/{id}` endpoint | Phase 1 Stream C | ✅ Complete |
| Backend `/api/v1/nodes/{id}/neighbors` endpoint | Phase 1 Stream C | ✅ Complete |
| Backend PATCH `/api/v1/edges/{id}` endpoint | Phase 1 Stream C | ✅ Complete |
| Backend `/api/v1/export/*` endpoints | Phase 1 Stream C | ✅ Complete |
| Graph visualization with selection state | Phase 2 Stream C | ⏳ In Progress |
| TanStack Query setup | Phase 1 Stream A | ✅ Complete |
| shadcn/ui components | Phase 1 Stream A | ✅ Complete |

---

## 1. Backend API Contract

### GET /api/v1/nodes/{node_id} → NodeDetail | 404

**Response:**
```json
{
  "id": "svc:orders-service",
  "type": "Service",
  "name": "orders-service",
  "repo_id": "repo:ARCH/orders-service",
  "metadata": {
    "framework": "spring-boot",
    "summary": "Handles order lifecycle"
  },
  "aliases": [
    {
      "id": 1,
      "alias": "orders",
      "normalized_alias": "orders",
      "source": "match-rule",
      "created_at": "2025-01-15T10:30:00Z"
    }
  ],
  "created_at": "2025-01-10T08:00:00Z",
  "updated_at": "2025-01-15T10:30:00Z"
}
```

### GET /api/v1/nodes/{node_id}/neighbors → NeighborResponse

**Query Parameters:**
- `direction`: `in` | `out` | `both` (default: `both`)
- `depth`: 1-3 (default: 1)
- `edge_types?`: Comma-separated list of edge types to filter

**Response:**
```json
{
  "root": "svc:orders-service",
  "nodes": [
    {
      "id": "svc:customer-service",
      "type": "Service",
      "name": "customer-service",
      "repo_id": "repo:ARCH/customer-service",
      "aliases": ["customer"],
      "metadata": {},
      "created_at": "2025-01-10T08:00:00Z",
      "updated_at": "2025-01-10T08:00:00Z"
    }
  ],
  "edges": [
    {
      "id": "edge_1",
      "source_id": "svc:orders-service",
      "target_id": "svc:customer-service",
      "type": "CALLS",
      "confidence": "high",
      "evidence": [],
      "status": "discovered",
      "first_seen_scan_id": "scan_100",
      "last_seen_scan_id": "scan_123",
      "curation_note": null,
      "curated_by": null,
      "curated_at": null,
      "metadata": {},
      "created_at": "2025-01-10T08:00:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

### GET /api/v1/edges/{edge_id} → EdgeDetail | 404

**Response:**
```json
{
  "id": "edge_1",
  "source_id": "svc:orders-service",
  "target_id": "svc:customer-service",
  "type": "CALLS",
  "confidence": "high",
  "status": "discovered",
  "evidence": [
    {
      "kind": "code",
      "file": "src/main/java/com/arch/orders/client/CustomerClient.java",
      "locator": "@FeignClient(name=\"customer-service\")",
      "detail": "Explicit target name in Feign client annotation",
      "source_scan_id": "scan_123",
      "confidence": "high"
    }
  ],
  "first_seen_scan_id": "scan_100",
  "last_seen_scan_id": "scan_123",
  "curation_note": null,
  "curated_by": null,
  "curated_at": null,
  "metadata": {},
  "source_name": "orders-service",
  "target_name": "customer-service",
  "created_at": "2025-01-10T08:00:00Z",
  "updated_at": "2025-01-15T10:30:00Z"
}
```

### PATCH /api/v1/edges/{edge_id} → EdgeOut

**Request Body:**
```json
{
  "status": "confirmed",
  "note": "Verified in customer integration tests"
}
```

**Response:** Full updated `EdgeOut` object with `curated_by` set server-side from auth token

### Export Endpoints

**GET /api/v1/export/nodes**  
Query params: `format=csv|json`, `type=`, `repo_id=`  
Response: `StreamingResponse` with file download

**GET /api/v1/export/edges**  
Query params: `format=csv|json`, `type=`, `status=`, `confidence=`  
Response: `StreamingResponse` with file download

**GET /api/v1/export/graph**  
Query params: `format=csv|json`, `root_node_id=`, `depth=`, `node_types=`, `edge_types=`  
Response: `StreamingResponse` with file download

---

## 2. TypeScript Type Definitions

### Core Types

```typescript
// src/types/graph.ts (additions)

export type NodeType =
  | "Repository"
  | "Service"
  | "Database"
  | "Topic"
  | "ExternalSystem"
  | "CloudResource";

export type EdgeType =
  | "CONTAINS"
  | "CALLS"
  | "USES_DB"
  | "PUBLISHES_TO"
  | "CONSUMES_FROM"
  | "USES_CLOUD_RESOURCE";

export type EdgeStatus = "discovered" | "confirmed" | "rejected";

export type Confidence = "high" | "medium" | "low";

export interface NodeOut {
  id: string;
  type: string;
  name: string;
  repo_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface NodeAlias {
  id: number;
  alias: string;
  normalized_alias: string;
  source: string;
  created_at: string;
}

export interface NodeDetail extends NodeOut {
  aliases: NodeAlias[];
}

export interface EdgeOut {
  id: string;
  source_id: string;
  target_id: string;
  type: string;
  confidence: string;
  evidence: Array<Record<string, unknown>>;
  status: string;
  first_seen_scan_id: string | null;
  last_seen_scan_id: string | null;
  curation_note: string | null;
  curated_by: string | null;
  curated_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface EdgeDetail extends EdgeOut {
  source_name: string | null;
  target_name: string | null;
}

export interface EvidenceItem {
  kind: "config" | "code" | "filename" | "manual";
  file: string | null;
  locator: string | null;
  detail: string;
  source_scan_id: string | null;
  confidence: Confidence;
}

export interface NeighborResponse {
  root: string;
  nodes: NodeOut[];
  edges: EdgeOut[];
}

export interface EdgeCurationRequest {
  status: "confirmed" | "rejected" | "discovered";
  note?: string;
}

export type GraphSelection =
  | { kind: "node"; nodeId: string }
  | { kind: "edge"; edgeId: string }
  | null;

export type ExportFormat = "csv" | "json";

export type ExportScope = "nodes" | "edges" | "graph";
```

---

## 3. File-by-File Specification

### 3.1 `src/features/edges/queries.ts`

Query key factory and query options for edge detail.

```typescript
import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { EdgeDetail } from "@/types/graph";

export const edgeKeys = {
  all: ["edges"] as const,
  lists: () => [...edgeKeys.all, "list"] as const,
  list: (filters: Record<string, unknown>) =>
    [...edgeKeys.lists(), filters] as const,
  details: () => [...edgeKeys.all, "detail"] as const,
  detail: (id: string) => [...edgeKeys.details(), id] as const,
};

export function edgeDetailQueryOptions(edgeId: string) {
  return queryOptions({
    queryKey: edgeKeys.detail(edgeId),
    queryFn: async () => {
      const response = await api.get<EdgeDetail>(`/api/v1/edges/${edgeId}`);
      return response.data;
    },
    staleTime: 1000 * 60 * 5, // 5 minutes
  });
}
```

### 3.2 `src/features/edges/mutations.ts`

Curation mutation with optimistic update.

```typescript
import {
  useMutation,
  useQueryClient,
  type UseMutationOptions,
} from "@tanstack/react-query";
import { api } from "@/lib/api";
import { edgeKeys } from "./queries";
import { graphKeys } from "@/features/graph/queries";
import type { EdgeOut, EdgeCurationRequest, EdgeDetail } from "@/types/graph";
import { toast } from "sonner";

interface CurateEdgeVariables {
  edgeId: string;
  body: EdgeCurationRequest;
}

export function useCurateEdge(
  options?: UseMutationOptions<EdgeOut, Error, CurateEdgeVariables>
) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ edgeId, body }: CurateEdgeVariables) => {
      const response = await api.patch<EdgeOut>(
        `/api/v1/edges/${edgeId}`,
        body
      );
      return response.data;
    },
    onMutate: async ({ edgeId, body }) => {
      // Cancel outgoing queries
      await queryClient.cancelQueries({ queryKey: edgeKeys.detail(edgeId) });

      // Snapshot previous value
      const previous = queryClient.getQueryData<EdgeDetail>(
        edgeKeys.detail(edgeId)
      );

      // Optimistically update
      queryClient.setQueryData<EdgeDetail>(
        edgeKeys.detail(edgeId),
        (old) => {
          if (!old) return old;
          return {
            ...old,
            status: body.status,
            curation_note: body.note ?? null,
          };
        }
      );

      return { previous };
    },
    onError: (err, variables, context) => {
      // Rollback on error
      if (context?.previous) {
        queryClient.setQueryData(
          edgeKeys.detail(variables.edgeId),
          context.previous
        );
      }
      toast.error("Failed to save curation");
    },
    onSuccess: () => {
      toast.success("Edge curation saved");
      // Invalidate graph queries to update edge colors
      queryClient.invalidateQueries({ queryKey: graphKeys.all });
    },
    onSettled: (data, error, variables) => {
      // Always refetch after mutation settles
      queryClient.invalidateQueries({
        queryKey: edgeKeys.detail(variables.edgeId),
      });
    },
    ...options,
  });
}
```

### 3.3 `src/features/edges/hooks.ts`

Convenience hooks wrapping queries and mutations.

```typescript
import { useQuery } from "@tanstack/react-query";
import { edgeDetailQueryOptions } from "./queries";
import { useCurateEdge } from "./mutations";

export function useEdgeDetail(edgeId: string) {
  return useQuery(edgeDetailQueryOptions(edgeId));
}

export { useCurateEdge };
```

### 3.4 `src/features/nodes/queries.ts`

Query options for node detail and neighbors.

```typescript
import { queryOptions } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { NodeDetail, NeighborResponse } from "@/types/graph";

export const nodeKeys = {
  all: ["nodes"] as const,
  lists: () => [...nodeKeys.all, "list"] as const,
  list: (filters: Record<string, unknown>) =>
    [...nodeKeys.lists(), filters] as const,
  details: () => [...nodeKeys.all, "detail"] as const,
  detail: (id: string) => [...nodeKeys.details(), id] as const,
  neighbors: (id: string, params: Record<string, unknown>) =>
    [...nodeKeys.detail(id), "neighbors", params] as const,
};

export function nodeDetailQueryOptions(nodeId: string) {
  return queryOptions({
    queryKey: nodeKeys.detail(nodeId),
    queryFn: async () => {
      const response = await api.get<NodeDetail>(`/api/v1/nodes/${nodeId}`);
      return response.data;
    },
    staleTime: 1000 * 60 * 5, // 5 minutes
  });
}

interface NeighborParams {
  direction?: "in" | "out" | "both";
  depth?: number;
  edge_types?: string[];
}

export function nodeNeighborsQueryOptions(
  nodeId: string,
  params: NeighborParams = {}
) {
  return queryOptions({
    queryKey: nodeKeys.neighbors(nodeId, params),
    queryFn: async () => {
      const searchParams = new URLSearchParams();
      if (params.direction) searchParams.set("direction", params.direction);
      if (params.depth) searchParams.set("depth", params.depth.toString());
      if (params.edge_types) searchParams.set("edge_types", params.edge_types.join(","));

      const url = `/api/v1/nodes/${nodeId}/neighbors?${searchParams.toString()}`;
      const response = await api.get<NeighborResponse>(url);
      return response.data;
    },
    staleTime: 1000 * 60 * 5,
  });
}
```

### 3.5 `src/features/nodes/hooks.ts`

Convenience hooks for nodes.

```typescript
import { useQuery } from "@tanstack/react-query";
import { nodeDetailQueryOptions, nodeNeighborsQueryOptions } from "./queries";

export function useNodeDetail(nodeId: string) {
  return useQuery(nodeDetailQueryOptions(nodeId));
}

interface UseNodeNeighborsParams {
  direction?: "in" | "out" | "both";
  depth?: number;
  edge_types?: string[];
}

export function useNodeNeighbors(
  nodeId: string,
  params: UseNodeNeighborsParams = {}
) {
  return useQuery(nodeNeighborsQueryOptions(nodeId, params));
}
```

### 3.6 `src/components/common/StatusBadge.tsx`

Edge status badge component.

```typescript
import { Badge } from "@/components/ui/badge";
import type { EdgeStatus } from "@/types/graph";

interface StatusBadgeProps {
  status: EdgeStatus;
}

const statusConfig: Record<
  EdgeStatus,
  { label: string; variant: "default" | "success" | "destructive" }
> = {
  discovered: { label: "Discovered", variant: "default" },
  confirmed: { label: "Confirmed", variant: "success" },
  rejected: { label: "Rejected", variant: "destructive" },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const config = statusConfig[status] ?? statusConfig.discovered;
  return <Badge variant={config.variant}>{config.label}</Badge>;
}
```

### 3.7 `src/components/common/ConfidenceBadge.tsx`

Confidence level badge component.

```typescript
import { Badge } from "@/components/ui/badge";
import type { Confidence } from "@/types/graph";
import { cn } from "@/lib/utils";

interface ConfidenceBadgeProps {
  confidence: Confidence;
}

const confidenceConfig: Record<
  Confidence,
  { label: string; className: string }
> = {
  high: { label: "High", className: "bg-green-100 text-green-800" },
  medium: { label: "Medium", className: "bg-amber-100 text-amber-800" },
  low: { label: "Low", className: "bg-gray-100 text-gray-800" },
};

export function ConfidenceBadge({ confidence }: ConfidenceBadgeProps) {
  const config = confidenceConfig[confidence] ?? confidenceConfig.low;
  return (
    <Badge variant="outline" className={cn(config.className)}>
      {config.label}
    </Badge>
  );
}
```

### 3.8 `src/components/panels/EvidenceAccordion.tsx`

Expandable evidence items for edge detail panel.

```typescript
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { ConfidenceBadge } from "@/components/common/ConfidenceBadge";
import type { EvidenceItem } from "@/types/graph";

interface EvidenceAccordionProps {
  evidence: EvidenceItem[];
}

const kindConfig: Record<
  EvidenceItem["kind"],
  { label: string; variant: "default" | "secondary" | "outline" }
> = {
  code: { label: "Code", variant: "default" },
  config: { label: "Config", variant: "secondary" },
  filename: { label: "Filename", variant: "outline" },
  manual: { label: "Manual", variant: "secondary" },
};

export function EvidenceAccordion({ evidence }: EvidenceAccordionProps) {
  if (evidence.length === 0) {
    return (
      <div className="text-sm text-muted-foreground">
        No evidence available
      </div>
    );
  }

  return (
    <Accordion type="multiple" className="space-y-2">
      {evidence.map((item, index) => {
        const kindLabel =
          kindConfig[item.kind]?.label ?? item.kind;
        const kindVariant =
          kindConfig[item.kind]?.variant ?? "default";

        return (
          <AccordionItem key={index} value={`evidence-${index}`}>
            <AccordionTrigger className="text-sm hover:no-underline">
              <div className="flex items-center gap-2">
                <Badge variant={kindVariant}>{kindLabel}</Badge>
                <ConfidenceBadge confidence={item.confidence} />
                {item.file && (
                  <span className="text-xs text-muted-foreground truncate max-w-[300px]">
                    {item.file}
                  </span>
                )}
              </div>
            </AccordionTrigger>
            <AccordionContent className="space-y-2 text-sm">
              {item.file && (
                <div>
                  <span className="font-medium">File: </span>
                  <code className="text-xs bg-muted px-1 py-0.5 rounded">
                    {item.file}
                  </code>
                </div>
              )}
              {item.locator && (
                <div>
                  <span className="font-medium">Locator: </span>
                  <code className="text-xs bg-muted px-1 py-0.5 rounded block mt-1">
                    {item.locator}
                  </code>
                </div>
              )}
              <div>
                <span className="font-medium">Detail: </span>
                <span className="text-muted-foreground">{item.detail}</span>
              </div>
              {item.source_scan_id && (
                <div className="text-xs text-muted-foreground">
                  Scan ID: {item.source_scan_id}
                </div>
              )}
            </AccordionContent>
          </AccordionItem>
        );
      })}
    </Accordion>
  );
}
```

### 3.9 `src/components/panels/CurationControls.tsx`

Curation controls for edge detail panel.

```typescript
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { useCurateEdge } from "@/features/edges/hooks";
import type { EdgeStatus } from "@/types/graph";

interface CurationControlsProps {
  edgeId: string;
  currentStatus: EdgeStatus;
  currentNote?: string | null;
}

export function CurationControls({
  edgeId,
  currentStatus,
  currentNote,
}: CurationControlsProps) {
  const [status, setStatus] = useState<EdgeStatus>(currentStatus);
  const [note, setNote] = useState(currentNote ?? "");
  const [showRejectDialog, setShowRejectDialog] = useState(false);

  const curateMutation = useCurateEdge();

  const handleSave = () => {
    if (status === "rejected" && currentStatus !== "rejected") {
      setShowRejectDialog(true);
      return;
    }
    confirmSave();
  };

  const confirmSave = () => {
    curateMutation.mutate({
      edgeId,
      body: { status, note: note.trim() || undefined },
    });
    setShowRejectDialog(false);
  };

  const hasChanges =
    status !== currentStatus || note.trim() !== (currentNote ?? "");

  return (
    <div className="space-y-4">
      <div>
        <Label className="text-sm font-medium">Curation Status</Label>
        <RadioGroup
          value={status}
          onValueChange={(value) => setStatus(value as EdgeStatus)}
          className="mt-2 space-y-2"
        >
          <div className="flex items-center space-x-2">
            <RadioGroupItem value="discovered" id="discovered" />
            <Label htmlFor="discovered" className="font-normal">
              Discovered
            </Label>
          </div>
          <div className="flex items-center space-x-2">
            <RadioGroupItem value="confirmed" id="confirmed" />
            <Label htmlFor="confirmed" className="font-normal">
              Confirm
            </Label>
          </div>
          <div className="flex items-center space-x-2">
            <RadioGroupItem value="rejected" id="rejected" />
            <Label htmlFor="rejected" className="font-normal">
              Reject
            </Label>
          </div>
        </RadioGroup>
      </div>

      <div>
        <div className="flex items-center justify-between mb-2">
          <Label htmlFor="note" className="text-sm font-medium">
            Note (optional)
          </Label>
          <span className="text-xs text-muted-foreground">
            {note.length}/2000
          </span>
        </div>
        <Textarea
          id="note"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={2000}
          placeholder="Add a note about this curation decision..."
          className="min-h-[80px]"
        />
      </div>

      <Button
        onClick={handleSave}
        disabled={!hasChanges || curateMutation.isPending}
        className="w-full"
      >
        {curateMutation.isPending ? "Saving..." : "Save Curation"}
      </Button>

      <AlertDialog open={showRejectDialog} onOpenChange={setShowRejectDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Reject Edge?</AlertDialogTitle>
            <AlertDialogDescription>
              This will mark the edge as rejected. Rejected edges remain visible
              in the graph but are visually distinct. You can change this
              decision later.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={confirmSave}>
              Reject Edge
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
```

### 3.10 `src/components/panels/NeighborList.tsx`

Clickable neighbor list for node detail panel.

```typescript
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfidenceBadge } from "@/components/common/ConfidenceBadge";
import { ChevronRight } from "lucide-react";
import type { NodeOut, EdgeOut } from "@/types/graph";

interface NeighborListProps {
  nodes: NodeOut[];
  edges: EdgeOut[];
  rootNodeId: string;
  onNavigate: (nodeId: string) => void;
}

interface GroupedNeighbor {
  node: NodeOut;
  edge: EdgeOut;
  direction: "incoming" | "outgoing";
}

export function NeighborList({
  nodes,
  edges,
  rootNodeId,
  onNavigate,
}: NeighborListProps) {
  // Group neighbors by direction
  const grouped = edges.reduce<{
    incoming: GroupedNeighbor[];
    outgoing: GroupedNeighbor[];
  }>(
    (acc, edge) => {
      const isIncoming = edge.target_id === rootNodeId;
      const neighborId = isIncoming ? edge.source_id : edge.target_id;
      const node = nodes.find((n) => n.id === neighborId);

      if (node) {
        const item = { node, edge, direction: isIncoming ? "incoming" as const : "outgoing" as const };
        acc[isIncoming ? "incoming" : "outgoing"].push(item);
      }

      return acc;
    },
    { incoming: [], outgoing: [] }
  );

  if (grouped.incoming.length === 0 && grouped.outgoing.length === 0) {
    return (
      <div className="text-sm text-muted-foreground text-center py-4">
        No neighbors found
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {grouped.incoming.length > 0 && (
        <div>
          <h4 className="text-sm font-medium mb-2">Incoming ({grouped.incoming.length})</h4>
          <div className="space-y-2">
            {grouped.incoming.map(({ node, edge }) => (
              <NeighborItem
                key={edge.id}
                node={node}
                edge={edge}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        </div>
      )}

      {grouped.outgoing.length > 0 && (
        <div>
          <h4 className="text-sm font-medium mb-2">Outgoing ({grouped.outgoing.length})</h4>
          <div className="space-y-2">
            {grouped.outgoing.map(({ node, edge }) => (
              <NeighborItem
                key={edge.id}
                node={node}
                edge={edge}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

interface NeighborItemProps {
  node: NodeOut;
  edge: EdgeOut;
  onNavigate: (nodeId: string) => void;
}

function NeighborItem({ node, edge, onNavigate }: NeighborItemProps) {
  return (
    <Button
      variant="ghost"
      className="w-full justify-start h-auto p-3 hover:bg-accent"
      onClick={() => onNavigate(node.id)}
    >
      <div className="flex items-center justify-between w-full gap-2">
        <div className="flex-1 min-w-0 text-left">
          <div className="font-medium text-sm truncate">{node.name}</div>
          <div className="flex items-center gap-2 mt-1">
            <Badge variant="outline" className="text-xs">
              {node.type}
            </Badge>
            <span className="text-xs text-muted-foreground">{edge.type}</span>
            <ConfidenceBadge confidence={edge.confidence as any} />
          </div>
        </div>
        <ChevronRight className="h-4 w-4 text-muted-foreground flex-shrink-0" />
      </div>
    </Button>
  );
}
```

### 3.11 `src/components/panels/NodeDetailPanel.tsx`

Node detail panel with tabs for overview and neighbors.

```typescript
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { useNodeDetail, useNodeNeighbors } from "@/features/nodes/hooks";
import { NeighborList } from "./NeighborList";
import { ExternalLink } from "lucide-react";
import { toast } from "sonner";

interface NodeDetailPanelProps {
  nodeId: string | null;
  onClose: () => void;
  onNavigate: (nodeId: string) => void;
}

export function NodeDetailPanel({
  nodeId,
  onClose,
  onNavigate,
}: NodeDetailPanelProps) {
  const nodeQuery = useNodeDetail(nodeId ?? "");
  const neighborsQuery = useNodeNeighbors(nodeId ?? "", {
    direction: "both",
    depth: 1,
  });

  const isOpen = nodeId !== null;

  // Handle 404 errors
  if (nodeQuery.isError && nodeQuery.error) {
    const error = nodeQuery.error as any;
    if (error.response?.status === 404) {
      toast.error("Node not found");
      onClose();
    }
  }

  return (
    <Sheet open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-[500px] sm:max-w-[500px] overflow-hidden flex flex-col">
        <SheetHeader>
          <SheetTitle>Node Details</SheetTitle>
        </SheetHeader>

        {nodeQuery.isLoading ? (
          <NodeDetailSkeleton />
        ) : nodeQuery.data ? (
          <ScrollArea className="flex-1">
            <Tabs defaultValue="overview" className="w-full">
              <TabsList className="w-full">
                <TabsTrigger value="overview" className="flex-1">
                  Overview
                </TabsTrigger>
                <TabsTrigger value="neighbors" className="flex-1">
                  Neighbors
                </TabsTrigger>
              </TabsList>

              <TabsContent value="overview" className="space-y-4 mt-4">
                <div>
                  <h2 className="text-2xl font-bold">{nodeQuery.data.name}</h2>
                  <Badge className="mt-2">{nodeQuery.data.type}</Badge>
                </div>

                {nodeQuery.data.repo_id && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-sm">Repository</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <a
                        href={`#/repos/${nodeQuery.data.repo_id}`}
                        className="flex items-center gap-2 text-sm text-blue-600 hover:underline"
                      >
                        {nodeQuery.data.repo_id}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </CardContent>
                  </Card>
                )}

                {Object.keys(nodeQuery.data.metadata).length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-sm">Metadata</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {Object.entries(nodeQuery.data.metadata).map(
                        ([key, value]) => (
                          <div key={key} className="grid grid-cols-3 gap-2">
                            <span className="text-sm font-medium">{key}:</span>
                            <span className="text-sm text-muted-foreground col-span-2">
                              {String(value)}
                            </span>
                          </div>
                        )
                      )}
                    </CardContent>
                  </Card>
                )}

                {nodeQuery.data.aliases.length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-sm">Aliases</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2">
                      {nodeQuery.data.aliases.map((alias) => (
                        <div key={alias.id} className="flex items-center justify-between">
                          <code className="text-sm bg-muted px-2 py-1 rounded">
                            {alias.alias}
                          </code>
                          <Badge variant="outline" className="text-xs">
                            {alias.source}
                          </Badge>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                )}
              </TabsContent>

              <TabsContent value="neighbors" className="mt-4">
                {neighborsQuery.isLoading ? (
                  <div className="space-y-2">
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                  </div>
                ) : neighborsQuery.data ? (
                  <NeighborList
                    nodes={neighborsQuery.data.nodes}
                    edges={neighborsQuery.data.edges}
                    rootNodeId={nodeQuery.data.id}
                    onNavigate={onNavigate}
                  />
                ) : null}
              </TabsContent>
            </Tabs>
          </ScrollArea>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function NodeDetailSkeleton() {
  return (
    <div className="space-y-4">
      <div>
        <Skeleton className="h-8 w-48 mb-2" />
        <Skeleton className="h-6 w-24" />
      </div>
      <Skeleton className="h-32 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  );
}
```

### 3.12 `src/components/panels/EdgeDetailPanel.tsx`

Edge detail panel with evidence and curation controls.

```typescript
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { useEdgeDetail } from "@/features/edges/hooks";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ConfidenceBadge } from "@/components/common/ConfidenceBadge";
import { EvidenceAccordion } from "./EvidenceAccordion";
import { CurationControls } from "./CurationControls";
import { ArrowRight } from "lucide-react";
import { toast } from "sonner";
import type { EvidenceItem, EdgeStatus } from "@/types/graph";

interface EdgeDetailPanelProps {
  edgeId: string | null;
  onClose: () => void;
}

export function EdgeDetailPanel({ edgeId, onClose }: EdgeDetailPanelProps) {
  const edgeQuery = useEdgeDetail(edgeId ?? "");

  const isOpen = edgeId !== null;

  // Handle 404 errors
  if (edgeQuery.isError && edgeQuery.error) {
    const error = edgeQuery.error as any;
    if (error.response?.status === 404) {
      toast.error("Edge not found");
      onClose();
    }
  }

  return (
    <Sheet open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-[500px] sm:max-w-[500px] overflow-hidden flex flex-col">
        <SheetHeader>
          <SheetTitle>Edge Details</SheetTitle>
        </SheetHeader>

        {edgeQuery.isLoading ? (
          <EdgeDetailSkeleton />
        ) : edgeQuery.data ? (
          <ScrollArea className="flex-1">
            <div className="space-y-6 pr-4">
              {/* Header */}
              <div>
                <div className="flex items-center gap-2 text-lg font-semibold">
                  <span>{edgeQuery.data.source_name ?? edgeQuery.data.source_id}</span>
                  <ArrowRight className="h-5 w-5 text-muted-foreground" />
                  <span>{edgeQuery.data.target_name ?? edgeQuery.data.target_id}</span>
                </div>
                <div className="flex items-center gap-2 mt-2">
                  <Badge>{edgeQuery.data.type}</Badge>
                  <StatusBadge status={edgeQuery.data.status as EdgeStatus} />
                  <ConfidenceBadge
                    confidence={edgeQuery.data.confidence as any}
                  />
                </div>
              </div>

              <Separator />

              {/* Evidence */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Evidence</CardTitle>
                </CardHeader>
                <CardContent>
                  <EvidenceAccordion
                    evidence={edgeQuery.data.evidence as EvidenceItem[]}
                  />
                </CardContent>
              </Card>

              {/* Scan Provenance */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Scan Provenance</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-sm">
                  <div>
                    <span className="font-medium">First seen: </span>
                    <code className="text-xs bg-muted px-1 py-0.5 rounded">
                      {edgeQuery.data.first_seen_scan_id ?? "N/A"}
                    </code>
                  </div>
                  <div>
                    <span className="font-medium">Last seen: </span>
                    <code className="text-xs bg-muted px-1 py-0.5 rounded">
                      {edgeQuery.data.last_seen_scan_id ?? "N/A"}
                    </code>
                  </div>
                </CardContent>
              </Card>

              {/* Existing Curation Info */}
              {edgeQuery.data.curated_by && (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">Curation History</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <div>
                      <span className="font-medium">Curated by: </span>
                      <span className="text-muted-foreground">
                        {edgeQuery.data.curated_by}
                      </span>
                    </div>
                    {edgeQuery.data.curated_at && (
                      <div>
                        <span className="font-medium">Curated at: </span>
                        <span className="text-muted-foreground">
                          {new Date(edgeQuery.data.curated_at).toLocaleString()}
                        </span>
                      </div>
                    )}
                    {edgeQuery.data.curation_note && (
                      <div>
                        <span className="font-medium">Note: </span>
                        <p className="text-muted-foreground mt-1">
                          {edgeQuery.data.curation_note}
                        </p>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              <Separator />

              {/* Curation Controls */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Curate Edge</CardTitle>
                </CardHeader>
                <CardContent>
                  <CurationControls
                    edgeId={edgeQuery.data.id}
                    currentStatus={edgeQuery.data.status as EdgeStatus}
                    currentNote={edgeQuery.data.curation_note}
                  />
                </CardContent>
              </Card>
            </div>
          </ScrollArea>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function EdgeDetailSkeleton() {
  return (
    <div className="space-y-4">
      <div>
        <Skeleton className="h-6 w-full mb-2" />
        <div className="flex gap-2">
          <Skeleton className="h-6 w-20" />
          <Skeleton className="h-6 w-24" />
          <Skeleton className="h-6 w-20" />
        </div>
      </div>
      <Skeleton className="h-32 w-full" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}
```

### 3.13 `src/features/graph/export.ts`

Export download handler.

```typescript
import { api } from "@/lib/api";
import type { ExportScope, ExportFormat } from "@/types/graph";

interface ExportFilters {
  // Node filters
  node_type?: string;
  repo_id?: string;

  // Edge filters
  edge_type?: string;
  edge_status?: string;
  confidence?: string;

  // Graph filters
  root_node_id?: string;
  depth?: number;
  node_types?: string[];
  edge_types?: string[];
}

export async function downloadExport(
  scope: ExportScope,
  format: ExportFormat,
  filters: ExportFilters
): Promise<void> {
  const params = new URLSearchParams();
  params.set("format", format);

  // Add scope-specific filters
  if (scope === "nodes") {
    if (filters.node_type) params.set("type", filters.node_type);
    if (filters.repo_id) params.set("repo_id", filters.repo_id);
  } else if (scope === "edges") {
    if (filters.edge_type) params.set("type", filters.edge_type);
    if (filters.edge_status) params.set("status", filters.edge_status);
    if (filters.confidence) params.set("confidence", filters.confidence);
  } else if (scope === "graph") {
    if (filters.root_node_id) params.set("root_node_id", filters.root_node_id);
    if (filters.depth) params.set("depth", filters.depth.toString());
    if (filters.node_types) params.set("node_types", filters.node_types.join(","));
    if (filters.edge_types) params.set("edge_types", filters.edge_types.join(","));
  }

  const url = `/api/v1/export/${scope}?${params.toString()}`;

  // Fetch with auth headers
  const response = await api.get(url, {
    responseType: "blob",
  });

  // Create download
  const blob = new Blob([response.data], {
    type: format === "csv" ? "text/csv" : "application/json",
  });
  const filename = `archlens-${scope}-${new Date().toISOString().slice(0, 10)}.${format}`;

  const downloadUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = downloadUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(downloadUrl);
}
```

### 3.14 `src/components/common/ExportModal.tsx`

Export dialog with scope, format, and filter options.

```typescript
import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Info, Download } from "lucide-react";
import { downloadExport } from "@/features/graph/export";
import { toast } from "sonner";
import type { ExportScope, ExportFormat } from "@/types/graph";

interface ExportModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  currentFilters?: {
    node_type?: string;
    edge_type?: string;
    edge_status?: string;
    confidence?: string;
  };
}

export function ExportModal({
  open,
  onOpenChange,
  currentFilters = {},
}: ExportModalProps) {
  const [scope, setScope] = useState<ExportScope>("nodes");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const [isExporting, setIsExporting] = useState(false);

  const handleExport = async () => {
    setIsExporting(true);
    try {
      await downloadExport(scope, format, currentFilters);
      toast.success("Export downloaded successfully");
      onOpenChange(false);
    } catch (error) {
      console.error("Export failed:", error);
      toast.error("Export failed. Please try again.");
    } finally {
      setIsExporting(false);
    }
  };

  const hasActiveFilters = Object.keys(currentFilters).some(
    (key) => currentFilters[key as keyof typeof currentFilters] !== undefined
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle>Export Data</DialogTitle>
          <DialogDescription>
            Choose what to export and in which format.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6 py-4">
          {/* Scope Selection */}
          <div className="space-y-3">
            <Label className="text-base font-medium">Export Scope</Label>
            <RadioGroup value={scope} onValueChange={(v) => setScope(v as ExportScope)}>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="nodes" id="scope-nodes" />
                <Label htmlFor="scope-nodes" className="font-normal">
                  Nodes only
                </Label>
              </div>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="edges" id="scope-edges" />
                <Label htmlFor="scope-edges" className="font-normal">
                  Edges only
                </Label>
              </div>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="graph" id="scope-graph" />
                <Label htmlFor="scope-graph" className="font-normal">
                  Full subgraph (nodes + edges)
                </Label>
              </div>
            </RadioGroup>
          </div>

          {/* Format Selection */}
          <div className="space-y-3">
            <Label className="text-base font-medium">Format</Label>
            <RadioGroup value={format} onValueChange={(v) => setFormat(v as ExportFormat)}>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="csv" id="format-csv" />
                <Label htmlFor="format-csv" className="font-normal">
                  CSV
                </Label>
              </div>
              <div className="flex items-center space-x-2">
                <RadioGroupItem value="json" id="format-json" />
                <Label htmlFor="format-json" className="font-normal">
                  JSON
                </Label>
              </div>
            </RadioGroup>
          </div>

          {/* Active Filters Info */}
          {hasActiveFilters && (
            <Alert>
              <Info className="h-4 w-4" />
              <AlertDescription>
                <strong>Active filters will be applied:</strong>
                <ul className="mt-2 space-y-1 text-sm">
                  {currentFilters.node_type && (
                    <li>Node type: {currentFilters.node_type}</li>
                  )}
                  {currentFilters.edge_type && (
                    <li>Edge type: {currentFilters.edge_type}</li>
                  )}
                  {currentFilters.edge_status && (
                    <li>Edge status: {currentFilters.edge_status}</li>
                  )}
                  {currentFilters.confidence && (
                    <li>Confidence: {currentFilters.confidence}</li>
                  )}
                </ul>
              </AlertDescription>
            </Alert>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={handleExport} disabled={isExporting}>
            {isExporting ? (
              <>
                <span className="animate-pulse">Exporting...</span>
              </>
            ) : (
              <>
                <Download className="h-4 w-4 mr-2" />
                Export
              </>
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
```

---

## 4. Implementation Order

The implementation should proceed in this exact order to maintain working increments:

1. **Create base query infrastructure** (30 min)
   - `src/features/edges/queries.ts`
   - `src/features/nodes/queries.ts`

2. **Create mutation with optimistic update** (30 min)
   - `src/features/edges/mutations.ts`

3. **Create convenience hooks** (15 min)
   - `src/features/edges/hooks.ts`
   - `src/features/nodes/hooks.ts`

4. **Create badge components** (20 min)
   - `src/components/common/StatusBadge.tsx`
   - `src/components/common/ConfidenceBadge.tsx`

5. **Create evidence display** (30 min)
   - `src/components/panels/EvidenceAccordion.tsx`

6. **Create curation controls** (45 min)
   - `src/components/panels/CurationControls.tsx`

7. **Create neighbor list** (30 min)
   - `src/components/panels/NeighborList.tsx`

8. **Create node detail panel** (60 min)
   - `src/components/panels/NodeDetailPanel.tsx`

9. **Create edge detail panel** (60 min)
   - `src/components/panels/EdgeDetailPanel.tsx`

10. **Create export handler** (30 min)
    - `src/features/graph/export.ts`

11. **Create export modal** (45 min)
    - `src/components/common/ExportModal.tsx`

12. **Wire panels into GraphPage** (30 min)
    - Integrate selection state from Stream C
    - Add conditional rendering of panels based on selection

13. **Wire export button into toolbar** (15 min)
    - Add export button to graph toolbar
    - Connect to ExportModal

14. **Create tests** (90 min)
    - `src/test/panels.test.tsx`
    - `src/test/export.test.tsx`
    - `src/test/curation.test.tsx`

**Total estimated time**: ~8 hours

---

## 5. Testing Strategy

### Unit Tests

All tests use Vitest + React Testing Library + MSW for API mocking.

#### 5.1 `src/test/panels.test.tsx`

**Test: `renders node detail panel with metadata`**
```typescript
test("renders node detail panel with metadata", async () => {
  server.use(
    http.get("/api/v1/nodes/:nodeId", () => {
      return HttpResponse.json({
        id: "svc:orders",
        type: "Service",
        name: "orders-service",
        repo_id: "repo:ARCH/orders",
        metadata: { framework: "spring-boot" },
        aliases: [],
        created_at: "2025-01-10T08:00:00Z",
        updated_at: "2025-01-10T08:00:00Z",
      });
    })
  );

  render(<NodeDetailPanel nodeId="svc:orders" onClose={vi.fn()} onNavigate={vi.fn()} />);
  
  expect(await screen.findByText("orders-service")).toBeInTheDocument();
  expect(screen.getByText("Service")).toBeInTheDocument();
  expect(screen.getByText("framework:")).toBeInTheDocument();
  expect(screen.getByText("spring-boot")).toBeInTheDocument();
});
```

**Test: `shows node aliases`**
```typescript
test("shows node aliases", async () => {
  server.use(
    http.get("/api/v1/nodes/:nodeId", () => {
      return HttpResponse.json({
        id: "svc:orders",
        type: "Service",
        name: "orders-service",
        repo_id: null,
        metadata: {},
        aliases: [
          { id: 1, alias: "orders", normalized_alias: "orders", source: "match-rule", created_at: "2025-01-10T08:00:00Z" }
        ],
        created_at: "2025-01-10T08:00:00Z",
        updated_at: "2025-01-10T08:00:00Z",
      });
    })
  );

  render(<NodeDetailPanel nodeId="svc:orders" onClose={vi.fn()} onNavigate={vi.fn()} />);
  
  expect(await screen.findByText("orders")).toBeInTheDocument();
  expect(screen.getByText("match-rule")).toBeInTheDocument();
});
```

**Test: `renders neighbor list grouped by direction`**
```typescript
test("renders neighbor list grouped by direction", async () => {
  server.use(
    http.get("/api/v1/nodes/:nodeId/neighbors", () => {
      return HttpResponse.json({
        root: "svc:orders",
        nodes: [
          { id: "svc:customer", type: "Service", name: "customer-service", repo_id: null, aliases: [], metadata: {}, created_at: "2025-01-10T08:00:00Z", updated_at: "2025-01-10T08:00:00Z" },
          { id: "db:orders-db", type: "Database", name: "orders-db", repo_id: null, aliases: [], metadata: {}, created_at: "2025-01-10T08:00:00Z", updated_at: "2025-01-10T08:00:00Z" }
        ],
        edges: [
          { id: "e1", source_id: "svc:orders", target_id: "svc:customer", type: "CALLS", confidence: "high", evidence: [], status: "discovered", first_seen_scan_id: null, last_seen_scan_id: null, curation_note: null, curated_by: null, curated_at: null, metadata: {}, created_at: "2025-01-10T08:00:00Z", updated_at: "2025-01-10T08:00:00Z" },
          { id: "e2", source_id: "svc:orders", target_id: "db:orders-db", type: "USES_DB", confidence: "high", evidence: [], status: "discovered", first_seen_scan_id: null, last_seen_scan_id: null, curation_note: null, curated_by: null, curated_at: null, metadata: {}, created_at: "2025-01-10T08:00:00Z", updated_at: "2025-01-10T08:00:00Z" }
        ]
      });
    })
  );

  render(<NeighborList nodes={...} edges={...} rootNodeId="svc:orders" onNavigate={vi.fn()} />);
  
  expect(await screen.findByText(/Outgoing \(2\)/)).toBeInTheDocument();
  expect(screen.getByText("customer-service")).toBeInTheDocument();
  expect(screen.getByText("orders-db")).toBeInTheDocument();
});
```

**Test: `navigates to neighbor on click`**
```typescript
test("navigates to neighbor on click", async () => {
  const onNavigate = vi.fn();
  
  // ... mock neighbors data ...

  render(<NeighborList ... onNavigate={onNavigate} />);
  
  const neighborButton = await screen.findByText("customer-service");
  await userEvent.click(neighborButton.closest("button")!);
  
  expect(onNavigate).toHaveBeenCalledWith("svc:customer");
});
```

**Test: `renders edge detail panel with evidence`**
```typescript
test("renders edge detail panel with evidence", async () => {
  server.use(
    http.get("/api/v1/edges/:edgeId", () => {
      return HttpResponse.json({
        id: "edge_1",
        source_id: "svc:orders",
        target_id: "svc:customer",
        source_name: "orders-service",
        target_name: "customer-service",
        type: "CALLS",
        confidence: "high",
        status: "discovered",
        evidence: [
          { kind: "code", file: "src/client/CustomerClient.java", locator: "@FeignClient", detail: "Explicit target", source_scan_id: "scan_123", confidence: "high" }
        ],
        first_seen_scan_id: "scan_100",
        last_seen_scan_id: "scan_123",
        curation_note: null,
        curated_by: null,
        curated_at: null,
        metadata: {},
        created_at: "2025-01-10T08:00:00Z",
        updated_at: "2025-01-10T08:00:00Z",
      });
    })
  );

  render(<EdgeDetailPanel edgeId="edge_1" onClose={vi.fn()} />);
  
  expect(await screen.findByText("orders-service")).toBeInTheDocument();
  expect(screen.getByText("customer-service")).toBeInTheDocument();
  expect(screen.getByText("CALLS")).toBeInTheDocument();
  expect(screen.getByText("High")).toBeInTheDocument(); // Confidence badge
});
```

**Test: `renders evidence accordion items`**
```typescript
test("renders evidence accordion items", async () => {
  const evidence = [
    { kind: "code", file: "src/client/CustomerClient.java", locator: "@FeignClient", detail: "Explicit target", source_scan_id: "scan_123", confidence: "high" }
  ];

  render(<EvidenceAccordion evidence={evidence} />);
  
  expect(screen.getByText("Code")).toBeInTheDocument();
  expect(screen.getByText("High")).toBeInTheDocument();
  
  // Expand accordion
  const trigger = screen.getByRole("button", { name: /Code/i });
  await userEvent.click(trigger);
  
  expect(await screen.findByText("@FeignClient")).toBeInTheDocument();
  expect(screen.getByText("Explicit target")).toBeInTheDocument();
});
```

**Test: `shows existing curation info`**
```typescript
test("shows existing curation info", async () => {
  server.use(
    http.get("/api/v1/edges/:edgeId", () => {
      return HttpResponse.json({
        id: "edge_1",
        source_id: "svc:orders",
        target_id: "svc:customer",
        source_name: "orders-service",
        target_name: "customer-service",
        type: "CALLS",
        confidence: "high",
        status: "confirmed",
        evidence: [],
        first_seen_scan_id: null,
        last_seen_scan_id: null,
        curation_note: "Verified in tests",
        curated_by: "user@example.com",
        curated_at: "2025-01-15T10:00:00Z",
        metadata: {},
        created_at: "2025-01-10T08:00:00Z",
        updated_at: "2025-01-15T10:00:00Z",
      });
    })
  );

  render(<EdgeDetailPanel edgeId="edge_1" onClose={vi.fn()} />);
  
  expect(await screen.findByText("user@example.com")).toBeInTheDocument();
  expect(screen.getByText("Verified in tests")).toBeInTheDocument();
});
```

#### 5.2 `src/test/curation.test.tsx`

**Test: `confirms edge and shows optimistic update`**
```typescript
test("confirms edge and shows optimistic update", async () => {
  const queryClient = new QueryClient();
  
  server.use(
    http.patch("/api/v1/edges/:edgeId", async ({ request }) => {
      const body = await request.json();
      expect(body).toEqual({ status: "confirmed", note: "Test note" });
      
      // Simulate delay
      await delay(100);
      
      return HttpResponse.json({
        id: "edge_1",
        status: "confirmed",
        curation_note: "Test note",
        curated_by: "user@example.com",
        curated_at: new Date().toISOString(),
        // ... other fields
      });
    })
  );

  render(
    <QueryClientProvider client={queryClient}>
      <CurationControls edgeId="edge_1" currentStatus="discovered" currentNote={null} />
    </QueryClientProvider>
  );
  
  // Change status
  const confirmRadio = screen.getByLabelText("Confirm");
  await userEvent.click(confirmRadio);
  
  // Add note
  const noteTextarea = screen.getByPlaceholderText(/Add a note/);
  await userEvent.type(noteTextarea, "Test note");
  
  // Save
  const saveButton = screen.getByRole("button", { name: /Save Curation/ });
  await userEvent.click(saveButton);
  
  // Should show success toast
  expect(await screen.findByText("Edge curation saved")).toBeInTheDocument();
});
```

**Test: `rejects edge with note and confirmation dialog`**
```typescript
test("rejects edge with note and confirmation dialog", async () => {
  const queryClient = new QueryClient();
  
  server.use(
    http.patch("/api/v1/edges/:edgeId", async () => {
      return HttpResponse.json({
        id: "edge_1",
        status: "rejected",
        curation_note: "Invalid edge",
        // ... other fields
      });
    })
  );

  render(
    <QueryClientProvider client={queryClient}>
      <CurationControls edgeId="edge_1" currentStatus="discovered" currentNote={null} />
    </QueryClientProvider>
  );
  
  // Select reject
  const rejectRadio = screen.getByLabelText("Reject");
  await userEvent.click(rejectRadio);
  
  // Add note
  const noteTextarea = screen.getByPlaceholderText(/Add a note/);
  await userEvent.type(noteTextarea, "Invalid edge");
  
  // Click save
  const saveButton = screen.getByRole("button", { name: /Save Curation/ });
  await userEvent.click(saveButton);
  
  // Should show confirmation dialog
  expect(await screen.findByText("Reject Edge?")).toBeInTheDocument();
  
  // Confirm rejection
  const confirmButton = screen.getByRole("button", { name: /Reject Edge/ });
  await userEvent.click(confirmButton);
  
  // Should show success toast
  expect(await screen.findByText("Edge curation saved")).toBeInTheDocument();
});
```

**Test: `rolls back on curation error`**
```typescript
test("rolls back on curation error", async () => {
  const queryClient = new QueryClient();
  
  // Pre-populate cache with initial data
  queryClient.setQueryData(edgeKeys.detail("edge_1"), {
    id: "edge_1",
    status: "discovered",
    curation_note: null,
    // ... other fields
  });
  
  server.use(
    http.patch("/api/v1/edges/:edgeId", () => {
      return HttpResponse.json(
        { detail: "Server error" },
        { status: 500 }
      );
    })
  );

  render(
    <QueryClientProvider client={queryClient}>
      <CurationControls edgeId="edge_1" currentStatus="discovered" currentNote={null} />
    </QueryClientProvider>
  );
  
  // Change status
  const confirmRadio = screen.getByLabelText("Confirm");
  await userEvent.click(confirmRadio);
  
  // Save
  const saveButton = screen.getByRole("button", { name: /Save Curation/ });
  await userEvent.click(saveButton);
  
  // Should show error toast
  expect(await screen.findByText("Failed to save curation")).toBeInTheDocument();
  
  // Verify rollback: status should still show as discovered
  const discoveredRadio = screen.getByLabelText("Discovered");
  expect(discoveredRadio).toBeChecked();
});
```

**Test: `curated_by is not editable`**
```typescript
test("curated_by is not editable", () => {
  render(<CurationControls edgeId="edge_1" currentStatus="discovered" currentNote={null} />);
  
  // Should not have any input field for curated_by
  const inputs = screen.queryAllByRole("textbox");
  const curatedByInput = inputs.find(input => 
    input.getAttribute("name") === "curated_by" || 
    input.getAttribute("id") === "curated_by"
  );
  
  expect(curatedByInput).toBeUndefined();
});
```

#### 5.3 `src/test/export.test.tsx`

**Test: `opens export modal`**
```typescript
test("opens export modal", async () => {
  const onOpenChange = vi.fn();
  
  render(<ExportModal open={true} onOpenChange={onOpenChange} />);
  
  expect(screen.getByText("Export Data")).toBeInTheDocument();
  expect(screen.getByText("Nodes only")).toBeInTheDocument();
  expect(screen.getByText("CSV")).toBeInTheDocument();
});
```

**Test: `exports nodes as CSV`**
```typescript
test("exports nodes as CSV", async () => {
  const mockGet = vi.fn().mockResolvedValue({
    data: new Blob(["id,name\nsvc:orders,orders-service"], { type: "text/csv" })
  });
  
  vi.mocked(api.get).mockImplementation(mockGet);

  render(<ExportModal open={true} onOpenChange={vi.fn()} />);
  
  // Select scope (nodes already selected by default)
  // Select format (CSV already selected by default)
  
  // Click export
  const exportButton = screen.getByRole("button", { name: /Export/ });
  await userEvent.click(exportButton);
  
  // Verify API call
  expect(mockGet).toHaveBeenCalledWith(
    expect.stringContaining("/api/v1/export/nodes?format=csv"),
    expect.objectContaining({ responseType: "blob" })
  );
  
  // Should show success toast
  expect(await screen.findByText("Export downloaded successfully")).toBeInTheDocument();
});
```

**Test: `exports graph as JSON`**
```typescript
test("exports graph as JSON", async () => {
  const currentFilters = {
    node_type: "Service",
    edge_type: "CALLS"
  };
  
  const mockGet = vi.fn().mockResolvedValue({
    data: new Blob(['{"nodes":[],"edges":[]}'], { type: "application/json" })
  });
  
  vi.mocked(api.get).mockImplementation(mockGet);

  render(<ExportModal open={true} onOpenChange={vi.fn()} currentFilters={currentFilters} />);
  
  // Select graph scope
  const graphRadio = screen.getByLabelText("Full subgraph (nodes + edges)");
  await userEvent.click(graphRadio);
  
  // Select JSON format
  const jsonRadio = screen.getByLabelText("JSON");
  await userEvent.click(jsonRadio);
  
  // Should show active filters info
  expect(screen.getByText("Node type: Service")).toBeInTheDocument();
  expect(screen.getByText("Edge type: CALLS")).toBeInTheDocument();
  
  // Click export
  const exportButton = screen.getByRole("button", { name: /Export/ });
  await userEvent.click(exportButton);
  
  // Verify API call includes filters
  expect(mockGet).toHaveBeenCalledWith(
    expect.stringContaining("format=json"),
    expect.objectContaining({ responseType: "blob" })
  );
});
```

**Test: `shows loading during export download`**
```typescript
test("shows loading during export download", async () => {
  const mockGet = vi.fn().mockImplementation(() => 
    new Promise(resolve => setTimeout(() => resolve({ data: new Blob([]) }), 1000))
  );
  
  vi.mocked(api.get).mockImplementation(mockGet);

  render(<ExportModal open={true} onOpenChange={vi.fn()} />);
  
  // Click export
  const exportButton = screen.getByRole("button", { name: /Export/ });
  await userEvent.click(exportButton);
  
  // Should show loading state
  expect(await screen.findByText("Exporting...")).toBeInTheDocument();
  expect(exportButton).toBeDisabled();
});
```

**Test: `closes panel on close button`**
```typescript
test("closes panel on close button", async () => {
  const onClose = vi.fn();
  
  server.use(
    http.get("/api/v1/nodes/:nodeId", () => {
      return HttpResponse.json({
        id: "svc:orders",
        type: "Service",
        name: "orders-service",
        repo_id: null,
        metadata: {},
        aliases: [],
        created_at: "2025-01-10T08:00:00Z",
        updated_at: "2025-01-10T08:00:00Z",
      });
    })
  );

  render(<NodeDetailPanel nodeId="svc:orders" onClose={onClose} onNavigate={vi.fn()} />);
  
  // Wait for panel to load
  await screen.findByText("orders-service");
  
  // Click close (Sheet close button)
  const closeButton = screen.getByRole("button", { name: /close/i });
  await userEvent.click(closeButton);
  
  expect(onClose).toHaveBeenCalled();
});
```

### Integration Tests

Integration tests should verify:
1. Panel opens when node/edge is selected in graph
2. Selection state is properly managed
3. Panel closes when selection is cleared
4. Navigation between nodes works correctly
5. Curation updates are reflected in the graph visualization

These tests will be added after wiring panels into GraphPage.

---

## 6. Error Handling

| Error Scenario | HTTP Status | Frontend Response | User Experience |
|---|---|---|---|
| Node not found | 404 | Toast "Node not found" | Close panel, clear selection |
| Edge not found | 404 | Toast "Edge not found" | Close panel, clear selection |
| Curation save failure | 500 | Rollback optimistic update, toast error | Panel stays open, show error message, allow retry |
| Curation validation error | 422 | Toast validation error | Highlight invalid fields, keep panel open |
| Export failure | 500 | Toast "Export failed. Please try again." | Keep modal open, allow retry |
| Network error (any request) | N/A | Toast generic "Network error" | Keep current UI state, allow user to retry |
| Unauthorized | 401 | Redirect to login | Clear all state |
| Rate limit | 429 | Toast "Too many requests" | Disable action temporarily |

### Error Recovery Strategies

**Optimistic Update Rollback**
```typescript
onError: (err, variables, context) => {
  // Restore previous data from snapshot
  if (context?.previous) {
    queryClient.setQueryData(
      edgeKeys.detail(variables.edgeId),
      context.previous
    );
  }
  toast.error("Failed to save curation");
},
```

**Retry on Export Failure**
- Keep modal open after error
- Show error message with "Try Again" button
- Do not auto-retry to avoid hitting rate limits

**404 Handling**
- Immediately close panel
- Clear selection state
- Show brief toast notification
- Do not block user from continuing workflow

---

## 7. Gotchas & Pitfalls Register

| # | Issue | Severity | Mitigation | Detection Method |
|---|---|---|---|---|
| 1 | `curated_by` must NEVER come from UI input | 🔴 Critical | No `curated_by` field in form; display server response only. Backend sets value from auth token. | Code review; test that no input exists |
| 2 | Optimistic update must use functional updater to avoid stale data | 🟡 High | Always use `setQueryData(key, (old) => ({...old, ...changes}))` form | Review mutation code; test race conditions |
| 3 | Export requires auth header but browser download can't set headers | 🟡 High | Use fetch + blob approach with `api.get(..., {responseType: 'blob'})`, not `window.open` | Integration test export flow |
| 4 | Evidence array items have varying shapes (some fields null) | 🟠 Medium | Defensive rendering: `{item.file && <div>...</div>}` for all nullable fields | Type checking; test with varied evidence |
| 5 | EdgeDetail has `source_name`/`target_name` but EdgeOut doesn't | 🟠 Medium | Use EdgeDetail type for panels; fall back to IDs if names are null | TypeScript errors; test with null names |
| 6 | Sheet must close when selection changes to different type | 🟠 Medium | Watch `selection.kind` changes in parent; if kind changes, previous panel closes | Test switching between node/edge selection |
| 7 | Large evidence arrays could make panel slow | 🟢 Low | Accordion is lazy — only expanded items render content | Performance profiling with large data |
| 8 | `note` field max 2000 chars — need client-side validation | 🟠 Medium | Character counter + `maxLength={2000}` on Textarea; backend also validates | Test with long notes |
| 9 | Rejected edges should still be visible but visually distinct | 🟠 Medium | Stream C handles graph styling based on status; panel shows full detail regardless | Visual regression test |
| 10 | Export filename should include timestamp for uniqueness | 🟢 Low | Use `archlens-${scope}-${YYYY-MM-DD}.${format}` format | Test multiple exports |
| 11 | Neighbor list could have duplicate edges (bidirectional) | 🟠 Medium | Backend returns each edge once; UI groups by direction based on `target_id === rootNodeId` | Test with bidirectional edges |
| 12 | Query cache invalidation on curation must update graph | 🟡 High | After curation success, invalidate `graphKeys.all` to refetch graph data | Test that graph updates after curation |
| 13 | Panel width (500px) may be too narrow on small screens | 🟢 Low | Use responsive classes: `w-[500px] sm:max-w-[500px]`; consider full-width on mobile | Test on mobile viewport |
| 14 | Evidence locator may contain very long code snippets | 🟢 Low | Use `<code>` with `max-w-full overflow-x-auto` for horizontal scroll | Test with long locators |
| 15 | TanStack Query stale time may show outdated data after external changes | 🟠 Medium | Set reasonable `staleTime` (5 min); rely on invalidation after mutations | Test data freshness |

### Critical Path Validations

Before marking Stream D complete:

1. ✅ Verify `curated_by` never appears as editable field
2. ✅ Test optimistic update rollback on network failure
3. ✅ Test export with auth headers (token included)
4. ✅ Test null/undefined evidence fields render gracefully
5. ✅ Test panel close on selection type change
6. ✅ Test graph invalidation after curation
7. ✅ Test character counter on note field
8. ✅ Test export filename timestamp format

---

## 8. File Inventory

### New Files (13)

| File | Lines | Purpose |
|---|---|---|
| `src/features/edges/queries.ts` | ~40 | Query keys and options for edge detail |
| `src/features/edges/mutations.ts` | ~60 | Curation mutation with optimistic update |
| `src/features/edges/hooks.ts` | ~15 | Convenience hooks |
| `src/features/nodes/queries.ts` | ~60 | Query keys and options for node detail/neighbors |
| `src/features/nodes/hooks.ts` | ~20 | Convenience hooks |
| `src/components/common/StatusBadge.tsx` | ~25 | Edge status badge component |
| `src/components/common/ConfidenceBadge.tsx` | ~25 | Confidence badge component |
| `src/components/panels/EvidenceAccordion.tsx` | ~80 | Evidence display with accordion |
| `src/components/panels/CurationControls.tsx` | ~120 | Curation form with optimistic update |
| `src/components/panels/NeighborList.tsx` | ~100 | Clickable neighbor list |
| `src/components/panels/NodeDetailPanel.tsx` | ~150 | Node detail sheet with tabs |
| `src/components/panels/EdgeDetailPanel.tsx` | ~160 | Edge detail sheet with curation |
| `src/features/graph/export.ts` | ~50 | Export download handler |
| `src/components/common/ExportModal.tsx` | ~140 | Export dialog |

**Total new frontend code**: ~1,045 lines

### Test Files (3)

| File | Lines | Purpose |
|---|---|---|
| `src/test/panels.test.tsx` | ~300 | Panel rendering and interaction tests |
| `src/test/curation.test.tsx` | ~200 | Curation flow and optimistic update tests |
| `src/test/export.test.tsx` | ~150 | Export functionality tests |

**Total test code**: ~650 lines

### Modified Files

| File | Changes | Purpose |
|---|---|---|
| `src/types/graph.ts` | Add `GraphSelection`, `ExportScope`, `ExportFormat` types | Type definitions for selection and export |
| `apps/web/src/pages/GraphPage.tsx` | Wire in panels based on selection state | Integrate panels with graph visualization |
| Graph toolbar component | Add export button | Trigger export modal |

---

## 9. Dependencies

### New shadcn/ui Components Required

If not already installed, add these shadcn/ui components:

```bash
npx shadcn-ui@latest add sheet
npx shadcn-ui@latest add tabs
npx shadcn-ui@latest add card
npx shadcn-ui@latest add scroll-area
npx shadcn-ui@latest add badge
npx shadcn-ui@latest add textarea
npx shadcn-ui@latest add radio-group
npx shadcn-ui@latest add alert-dialog
npx shadcn-ui@latest add accordion
npx shadcn-ui@latest add skeleton
npx shadcn-ui@latest add dialog
npx shadcn-ui@latest add alert
npx shadcn-ui@latest add separator
npx shadcn-ui@latest add label
```

### External Dependencies

All dependencies already present from Phase 1:
- `@tanstack/react-query` (already installed)
- `axios` (already installed via `@/lib/api`)
- `sonner` (toast notifications, already installed)
- `lucide-react` (icons, already installed)

---

## 10. Acceptance Criteria

Stream D is considered complete when:

- ✅ Node detail panel opens on node selection
- ✅ Node detail panel shows metadata, aliases, and neighbors
- ✅ Clicking a neighbor navigates the graph and updates selection
- ✅ Edge detail panel opens on edge selection
- ✅ Edge detail panel shows evidence in expandable accordion
- ✅ Curation controls allow confirm/reject with optional note
- ✅ Curation triggers optimistic update with rollback on error
- ✅ `curated_by` is set server-side (never editable in UI)
- ✅ Export modal opens from graph toolbar
- ✅ Export supports nodes, edges, and graph scopes
- ✅ Export supports CSV and JSON formats
- ✅ Export respects active graph filters
- ✅ Export triggers browser file download with auth headers
- ✅ All panels have loading states (Skeleton)
- ✅ All panels handle 404 errors gracefully
- ✅ All 16 named test cases pass
- ✅ TypeScript compiles without errors
- ✅ No console errors or warnings in browser
- ✅ All 15 gotchas validated

---

## 11. Animation & Interaction Policy

**Allowed Animations:**
- Sheet slide-in via Radix's built-in `data-state` transitions (no custom CSS)
- Accordion expand/collapse via Radix animations (no custom CSS)
- Badge color transitions via `transition-colors` utility class
- Loading pulse via `animate-pulse` utility class (export button only)

**Prohibited:**
- framer-motion animations
- Custom CSS keyframe animations
- Spring physics animations
- Gesture-based animations

**Interaction Patterns:**
- Panel closes on backdrop click (Sheet default behavior)
- Accordion items can be expanded independently (type="multiple")
- AlertDialog for destructive actions (reject edge)
- Toast notifications for success/error feedback

---

## 12. Security Considerations

1. **curated_by Field**
   - NEVER accept `curated_by` from request body
   - Backend extracts from auth token server-side
   - Frontend only displays value from response
   - Audit: No input field for `curated_by` in UI

2. **Export Authorization**
   - All export endpoints require authentication
   - Auth token passed via axios interceptors
   - Blob download uses authenticated fetch
   - No export URLs in browser history (POST form, not GET link)

3. **Input Validation**
   - Curation note max 2000 chars (frontend + backend)
   - Edge status enum validated (Pydantic Literal)
   - Query parameters sanitized (URLSearchParams)

4. **XSS Prevention**
   - All user-generated content (curation notes) rendered as text, not HTML
   - Evidence locators/details sanitized on backend
   - No `dangerouslySetInnerHTML` usage

---

## 13. Performance Considerations

1. **Query Caching**
   - Node detail: 5 min stale time
   - Edge detail: 5 min stale time
   - Neighbors: 5 min stale time
   - Invalidate on mutations

2. **Lazy Rendering**
   - Accordion content only renders when expanded
   - Panel content only renders when open
   - Neighbor list virtualizes if >100 items (future optimization)

3. **Optimistic Updates**
   - Immediate UI feedback on curation
   - No loading spinner for status changes
   - Rollback on error with toast notification

4. **Export Streaming**
   - Backend uses StreamingResponse
   - Frontend downloads as blob
   - No in-memory JSON parsing for large exports
   - Progress indication via loading state (no progress bar initially)

---

## 14. Future Enhancements (Out of Scope)

Items explicitly deferred to later phases:

1. **Batch Curation** — Select multiple edges and curate in one action
2. **Curation History** — View all past curation changes for an edge
3. **Evidence Voting** — Upvote/downvote individual evidence items
4. **Custom Export Filters** — Advanced filter builder in export modal
5. **Export Progress Bar** — Real-time progress for large exports
6. **Panel Resize** — Draggable panel width
7. **Panel Stacking** — Open multiple panels simultaneously
8. **Neighbor Depth Control** — UI control for neighbor depth (currently hardcoded to 1)
9. **Evidence Diff** — Compare evidence between scans
10. **Curation Comments** — Threaded discussion on edges

---

**Document Version**: 1.0  
**Last Updated**: 2025-01-27  
**Author**: ArchLens Development Team  
**Status**: Ready for Implementation
