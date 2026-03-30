import { Badge } from "@/components/ui/badge";
import type { ScanStatus } from "@/types";

const statusConfig: Record<ScanStatus, { label: string; className: string }> = {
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
    className: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
  },
  failed: {
    label: "Failed",
    className: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  },
  partial: {
    label: "Partial",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  },
};

interface ScanStatusBadgeProps {
  status: ScanStatus | string;
}

export function ScanStatusBadge({ status }: ScanStatusBadgeProps) {
  const config = statusConfig[status as ScanStatus] ?? { label: status, className: "" };
  return (
    <Badge variant="outline" className={config.className}>
      {config.label}
    </Badge>
  );
}
