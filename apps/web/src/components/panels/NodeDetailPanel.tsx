import { useEffect } from "react";
import React from "react";
import { toast } from "sonner";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { NeighborList } from "./NeighborList";
import { useNodeDetail, useNodeNeighbors } from "@/features/nodes/hooks";

interface NodeDetailPanelProps {
  nodeId: string | null;
  onClose: () => void;
  onNavigate: (nodeId: string) => void;
}

function NodeDetailContent({
  nodeId,
  onClose,
  onNavigate,
}: {
  nodeId: string;
  onClose: () => void;
  onNavigate: (nodeId: string) => void;
}) {
  const { data: node, isLoading, isError } = useNodeDetail(nodeId);
  const { data: neighbors } = useNodeNeighbors(nodeId);

  // ERRATA E10: error handling in useEffect, NOT during render
  useEffect(() => {
    if (isError) {
      toast.error("Node not found");
      onClose();
    }
  }, [isError, onClose]);

  if (isLoading) {
    return (
      <div className="space-y-4 px-6 py-4">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    );
  }

  if (!node) return null;

  const metadataEntries = Object.entries(node.metadata_json ?? {});

  return (
    <div className="px-6 py-4">
      <Tabs defaultValue="overview">
        <TabsList className="mb-4 w-full">
          <TabsTrigger value="overview" className="flex-1">
            Overview
          </TabsTrigger>
          <TabsTrigger value="neighbors" className="flex-1">
            Neighbors
          </TabsTrigger>
        </TabsList>

        {/* ── Overview Tab ── */}
        <TabsContent value="overview" className="space-y-4">
          {/* Name + type */}
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-lg font-semibold">{node.name}</p>
            </div>
            <Badge variant="outline">{node.type}</Badge>
          </div>

          <Separator />

          {/* Repository */}
          {node.repo_id && (
            <Card>
              <CardHeader className="pb-2 pt-4">
                <CardTitle className="text-sm">Repository</CardTitle>
              </CardHeader>
              <CardContent className="pb-4">
                {/* ERRATA E16: plain text, not a link */}
                <p className="font-mono text-sm">{node.repo_id}</p>
              </CardContent>
            </Card>
          )}

          {/* Metadata */}
          {metadataEntries.length > 0 && (
            <Card>
              <CardHeader className="pb-2 pt-4">
                <CardTitle className="text-sm">Metadata</CardTitle>
              </CardHeader>
              <CardContent className="pb-4">
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  {metadataEntries.map(([key, value]) => (
                    <React.Fragment key={key}>
                      <dt className="text-muted-foreground">{key}</dt>
                      <dd className="break-all">{String(value)}</dd>
                    </React.Fragment>
                  ))}
                </dl>
              </CardContent>
            </Card>
          )}

          {/* Aliases */}
          {(node.aliases?.length ?? 0) > 0 && (
            <Card>
              <CardHeader className="pb-2 pt-4">
                <CardTitle className="text-sm">Aliases</CardTitle>
              </CardHeader>
              <CardContent className="pb-4">
                <ul className="space-y-1">
                  {node.aliases?.map((alias) => (
                    <li key={alias.id} className="flex items-center gap-2 text-sm">
                      <span className="font-mono">{alias.alias}</span>
                      <Badge variant="outline" className="text-xs">
                        {alias.source}
                      </Badge>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          {/* Timestamps */}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <dt>ID</dt>
            <dd className="font-mono">{node.id}</dd>
            <dt>Created</dt>
            <dd>{new Date(node.created_at).toLocaleString()}</dd>
            <dt>Updated</dt>
            <dd>{new Date(node.updated_at).toLocaleString()}</dd>
          </dl>
        </TabsContent>

        {/* ── Neighbors Tab ── */}
        <TabsContent value="neighbors">
          {neighbors ? (
            <NeighborList
              rootNodeId={nodeId}
              nodes={neighbors.nodes}
              edges={neighbors.edges}
              onNavigate={onNavigate}
            />
          ) : (
            <p className="text-sm text-muted-foreground">Loading neighbors…</p>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

export function NodeDetailPanel({
  nodeId,
  onClose,
  onNavigate,
}: NodeDetailPanelProps) {
  return (
    <Sheet open={!!nodeId} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader className="px-6 pt-6">
          <SheetTitle>Node Details</SheetTitle>
        </SheetHeader>
        {nodeId && (
          <NodeDetailContent
            key={nodeId}
            nodeId={nodeId}
            onClose={onClose}
            onNavigate={onNavigate}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}
