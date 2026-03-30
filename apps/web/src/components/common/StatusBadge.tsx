import { Badge } from "@/components/ui/badge";
import type { EdgeStatus } from "@/types";

const statusConfig: Record<EdgeStatus, { label: string; className: string }> = {
  discovered: {
    label: "Discovered",
    className:
      "border-gray-300 bg-gray-100 text-gray-800 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200",
  },
  confirmed: {
    label: "Confirmed",
    className:
      "border-green-300 bg-green-100 text-green-800 dark:border-green-700 dark:bg-green-900 dark:text-green-200",
  },
  rejected: {
    label: "Rejected",
    className:
      "border-red-300 bg-red-100 text-red-800 dark:border-red-700 dark:bg-red-900 dark:text-red-200",
  },
};

interface StatusBadgeProps {
  status: EdgeStatus;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const config = statusConfig[status] ?? {
    label: status,
    className: "",
  };
  return (
    <Badge variant="outline" className={config.className}>
      {config.label}
    </Badge>
  );
}
