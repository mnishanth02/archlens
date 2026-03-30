import { useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { ScanStatusBadge } from "./ScanStatusBadge";
import { ScanProgressBar } from "./ScanProgressBar";
import { usePagination } from "@/hooks/usePagination";
import { useScanList } from "@/features/scans/hooks";
import { formatDistanceToNow, parseISO } from "date-fns";
import { ChevronLeft, ChevronRight } from "lucide-react";

interface ScanTableProps {
  onSelectScan: (scanId: string) => void;
}

export function ScanTable({ onSelectScan }: ScanTableProps) {
  const pagination = usePagination();
  const [statusFilter, setStatusFilter] = useState<string>("all");
  function handleStatusChange(value: string) {
    setStatusFilter(value);
    pagination.setPage(1);
  }

  const { data, isLoading } = useScanList({
    page: pagination.page,
    pageSize: pagination.pageSize,
    status: statusFilter === "all" ? undefined : statusFilter,
  });

  const totalPages = data ? Math.ceil(data.total / pagination.pageSize) : 0;

  if (isLoading) {
    return (
      <div className="space-y-2">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Select value={statusFilter} onValueChange={handleStatusChange}>
          <SelectTrigger className="w-40">
            <SelectValue placeholder="All statuses" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="queued">Queued</SelectItem>
            <SelectItem value="running">Running</SelectItem>
            <SelectItem value="succeeded">Succeeded</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
            <SelectItem value="partial">Partial</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Progress</TableHead>
              <TableHead>Trigger</TableHead>
              <TableHead>Created</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={5}
                  className="text-center text-muted-foreground"
                >
                  No scans found.
                </TableCell>
              </TableRow>
            )}
            {data?.items.map((scan) => (
              <TableRow
                key={scan.id}
                className="cursor-pointer transition-colors hover:bg-muted/50"
                onClick={() => onSelectScan(scan.id)}
              >
                <TableCell className="font-medium">
                  {scan.name ?? `Scan ${scan.id.slice(0, 8)}`}
                </TableCell>
                <TableCell>
                  <ScanStatusBadge status={scan.status} />
                </TableCell>
                <TableCell className="w-48">
                  <ScanProgressBar
                    total={scan.total_repos}
                    scanned={scan.scanned}
                    failed={scan.failed}
                  />
                </TableCell>
                <TableCell className="capitalize">{scan.trigger_type}</TableCell>
                <TableCell className="text-muted-foreground">
                  {formatDistanceToNow(parseISO(scan.created_at), {
                    addSuffix: true,
                  })}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-sm text-muted-foreground">
            Page {pagination.page} of {totalPages} ({data?.total ?? 0} total)
          </p>
          <div className="flex items-center gap-2">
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
