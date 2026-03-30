import { useEffect } from "react";
import { toast } from "sonner";
import { ArrowRight } from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { StatusBadge } from "@/components/common/StatusBadge";
import { ConfidenceBadge } from "@/components/common/ConfidenceBadge";
import { EvidenceAccordion } from "./EvidenceAccordion";
import { CurationControls } from "./CurationControls";
import { useEdgeDetail } from "@/features/edges/hooks";
import { ApiError } from "@/lib/api";
import type { EdgeStatus, Confidence, EvidenceItem } from "@/types";

interface EdgeDetailPanelProps {
  edgeId: string | null;
  onClose: () => void;
}

function EdgeDetailContent({
  edgeId,
  onClose,
}: {
  edgeId: string;
  onClose: () => void;
}) {
  const { data: edge, isLoading, isError, error } = useEdgeDetail(edgeId);

  // ERRATA E10: error handling in useEffect, NOT during render
  useEffect(() => {
    if (isError) {
      // ERRATA E12: use ApiError instanceof check
      if (error instanceof ApiError && error.status === 404) {
        toast.error("Edge not found");
      } else {
        toast.error("Failed to load edge details");
      }
      onClose();
    }
  }, [isError, error, onClose]);

  if (isLoading) {
    return (
      <div className="space-y-4 px-6 py-4">
        <Skeleton className="h-6 w-full" />
        <Skeleton className="h-4 w-3/4" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }

  if (!edge) return null;

  // Safely cast evidence items — API types use Record<string, unknown> but
  // the actual shape matches EvidenceItem
  const evidenceItems = (edge.evidence ?? []) as unknown as EvidenceItem[];

  return (
    <div className="space-y-4 px-6 py-4">
      {/* Source → Target header */}
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate font-medium">
          {edge.source_name ?? edge.source_id}
        </span>
        <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground" />
        <span className="min-w-0 flex-1 truncate font-medium text-right">
          {edge.target_name ?? edge.target_id}
        </span>
      </div>

      {/* Type + Status + Confidence badges */}
      <div className="flex flex-wrap gap-2">
        <Badge variant="outline">{edge.type}</Badge>
        <StatusBadge status={edge.status as EdgeStatus} />
        <ConfidenceBadge confidence={edge.confidence as Confidence} />
      </div>

      <Separator />

      {/* Evidence */}
      <Card>
        <CardHeader className="pb-2 pt-4">
          <CardTitle className="text-sm">
            Evidence ({evidenceItems.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="pb-4">
          <EvidenceAccordion evidence={evidenceItems} />
        </CardContent>
      </Card>

      {/* Scan provenance */}
      <Card>
        <CardHeader className="pb-2 pt-4">
          <CardTitle className="text-sm">Scan Provenance</CardTitle>
        </CardHeader>
        <CardContent className="pb-4">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
            <dt className="text-muted-foreground">First seen</dt>
            <dd className="font-mono">
              {edge.first_seen_scan_id ?? "—"}
            </dd>
            <dt className="text-muted-foreground">Last seen</dt>
            <dd className="font-mono">
              {edge.last_seen_scan_id ?? "—"}
            </dd>
          </dl>
        </CardContent>
      </Card>

      {/* Curation history (only if curated) */}
      {edge.curated_by && (
        <Card>
          <CardHeader className="pb-2 pt-4">
            <CardTitle className="text-sm">Curation History</CardTitle>
          </CardHeader>
          <CardContent className="pb-4">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
              <dt className="text-muted-foreground">Curated by</dt>
              <dd>{edge.curated_by}</dd>
              <dt className="text-muted-foreground">Curated at</dt>
              <dd>
                {edge.curated_at
                  ? new Date(edge.curated_at).toLocaleString()
                  : "—"}
              </dd>
              {edge.curation_note && (
                <>
                  <dt className="col-span-2 text-muted-foreground">Note</dt>
                  <dd className="col-span-2">{edge.curation_note}</dd>
                </>
              )}
            </dl>
          </CardContent>
        </Card>
      )}

      {/* Curation controls */}
      <Card>
        <CardHeader className="pb-2 pt-4">
          <CardTitle className="text-sm">Curate</CardTitle>
        </CardHeader>
        <CardContent className="pb-4">
          <CurationControls
            edgeId={edgeId}
            currentStatus={edge.status as EdgeStatus}
            currentNote={edge.curation_note ?? null}
          />
        </CardContent>
      </Card>
    </div>
  );
}

export function EdgeDetailPanel({ edgeId, onClose }: EdgeDetailPanelProps) {
  return (
    <Sheet open={!!edgeId} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader className="px-6 pt-6">
          <SheetTitle>Edge Details</SheetTitle>
        </SheetHeader>
        {edgeId && (
          <EdgeDetailContent key={edgeId} edgeId={edgeId} onClose={onClose} />
        )}
      </SheetContent>
    </Sheet>
  );
}
