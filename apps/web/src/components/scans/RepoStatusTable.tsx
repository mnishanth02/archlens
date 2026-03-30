import { useEffect } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useScanRepoStatuses } from "@/features/scans/hooks";
import { usePagination } from "@/hooks/usePagination";
import { formatDistanceToNow, parseISO } from "date-fns";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { RepoScanStatus } from "@/types";

const repoStatusConfig: Record<
  RepoScanStatus,
  { label: string; className: string }
> = {
  queued: {
    label: "Queued",
    className: "bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-200",
  },
  running: {
    label: "Running",
    className: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  },
  succeeded: {
    label: "Succeeded",
    className:
      "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
  },
  failed: {
    label: "Failed",
    className: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  },
};

interface RepoStatusTableProps {
  scanId: string;
}

export function RepoStatusTable({ scanId }: RepoStatusTableProps) {
  const pagination = usePagination({ initialPageSize: 10 });

  // Reset to page 1 whenever the scan changes so stale page state doesn't
  // produce an empty table when the new scan has fewer pages.
  useEffect(() => {
    pagination.setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanId]);

  const { data, isLoading } = useScanRepoStatuses(scanId, {
    page: String(pagination.page),
    page_size: String(pagination.pageSize),
  });

  const totalPages = data ? Math.ceil(data.total / pagination.pageSize) : 0;

  if (isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Repo</TableHead>
              <TableHead>Branch</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Warnings</TableHead>
              <TableHead>Started</TableHead>
              <TableHead>Completed</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="text-center text-muted-foreground"
                >
                  No repository statuses found.
                </TableCell>
              </TableRow>
            )}
            {data?.items.map((item) => {
              const cfg = repoStatusConfig[item.status as RepoScanStatus] ?? {
                label: item.status,
                className: "",
              };
              return (
                <TableRow key={item.id}>
                  <TableCell className="font-medium">
                    <span className="text-xs text-muted-foreground">
                      {item.project_key}/
                    </span>
                    {item.repo_name}
                  </TableCell>
                  <TableCell>{item.branch ?? "—"}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className={cfg.className}>
                      {cfg.label}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {item.warnings.length > 0 ? (
                      <span className="text-amber-600 dark:text-amber-400">
                        {item.warnings.length}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-xs">
                    {item.started_at
                      ? formatDistanceToNow(parseISO(item.started_at), {
                          addSuffix: true,
                        })
                      : "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-xs">
                    {item.completed_at
                      ? formatDistanceToNow(parseISO(item.completed_at), {
                          addSuffix: true,
                        })
                      : "—"}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">
            Page {pagination.page} of {totalPages} ({data?.total ?? 0} repos)
          </p>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="sm"
              onClick={() => pagination.setPage(pagination.page - 1)}
              disabled={pagination.page <= 1}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => pagination.setPage(pagination.page + 1)}
              disabled={pagination.page >= totalPages}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
