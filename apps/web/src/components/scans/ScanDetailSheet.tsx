import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { ScanStatusBadge } from "./ScanStatusBadge";
import { ScanProgressBar } from "./ScanProgressBar";
import { RepoStatusTable } from "./RepoStatusTable";
import { RetryButton } from "./RetryButton";
import { useScanDetail } from "@/features/scans/hooks";
import { useSSE } from "@/hooks/useSSE";
import { formatDistanceToNow, parseISO } from "date-fns";
import { Wifi, WifiOff, AlertTriangle } from "lucide-react";

interface ScanDetailSheetProps {
  scanId: string | null;
  onClose: () => void;
}

function SSEStatusIndicator({
  connected,
  degraded,
}: {
  connected: boolean;
  degraded: boolean;
}) {
  if (connected) {
    return (
      <Badge
        variant="outline"
        className="gap-1 border-green-300 bg-green-50 text-green-700 dark:border-green-700 dark:bg-green-950 dark:text-green-300"
      >
        <Wifi className="h-3 w-3" />
        Live
      </Badge>
    );
  }
  if (degraded) {
    return (
      <Badge
        variant="outline"
        className="gap-1 border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-300"
      >
        <AlertTriangle className="h-3 w-3" />
        Degraded
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      className="gap-1 border-gray-300 bg-gray-50 text-gray-600 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-400"
    >
      <WifiOff className="h-3 w-3" />
      Offline
    </Badge>
  );
}

function ScanDetailContent({ scanId }: { scanId: string }) {
  const { data: scan, isLoading } = useScanDetail(scanId);
  const { connected, degraded } = useSSE(scanId);

  if (isLoading) {
    return (
      <div className="space-y-4 px-6 py-4">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-2/3" />
      </div>
    );
  }

  if (!scan) {
    return (
      <p className="px-6 py-4 text-muted-foreground">Scan not found.</p>
    );
  }

  return (
    <div className="space-y-6 px-6 py-4">
      {/* Header row: status + SSE indicator */}
      <div className="flex items-center gap-3">
        <ScanStatusBadge status={scan.status} />
        <SSEStatusIndicator connected={connected} degraded={degraded} />
        {scan.failed > 0 && (
          <RetryButton scanId={scan.id} failedCount={scan.failed} />
        )}
      </div>

      {/* Progress */}
      <ScanProgressBar
        total={scan.total_repos}
        scanned={scan.scanned}
        failed={scan.failed}
      />

      {/* Metadata */}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <dt className="text-muted-foreground">Trigger</dt>
        <dd className="capitalize">{scan.trigger_type}</dd>

        <dt className="text-muted-foreground">Created</dt>
        <dd>
          {formatDistanceToNow(parseISO(scan.created_at), { addSuffix: true })}
        </dd>

        <dt className="text-muted-foreground">Updated</dt>
        <dd>
          {formatDistanceToNow(parseISO(scan.updated_at), { addSuffix: true })}
        </dd>

        <dt className="text-muted-foreground">ID</dt>
        <dd className="font-mono text-xs">{scan.id}</dd>
      </dl>

      <Separator />

      {/* Repo status table */}
      <div>
        <p className="mb-3 text-sm font-medium">Repository statuses</p>
        <RepoStatusTable scanId={scan.id} />
      </div>
    </div>
  );
}

export function ScanDetailSheet({ scanId, onClose }: ScanDetailSheetProps) {
  return (
    <Sheet open={!!scanId} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        <SheetHeader className="px-6 pt-6">
          <SheetTitle>
            {scanId ? `Scan details` : "Scan"}
          </SheetTitle>
        </SheetHeader>
        {scanId && <ScanDetailContent scanId={scanId} />}
      </SheetContent>
    </Sheet>
  );
}
