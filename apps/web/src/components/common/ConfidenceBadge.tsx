import { Badge } from "@/components/ui/badge";
import type { Confidence } from "@/types";

const confidenceConfig: Record<
  Confidence,
  { label: string; className: string }
> = {
  high: {
    label: "High",
    className:
      "border-green-300 bg-green-100 text-green-800 dark:border-green-700 dark:bg-green-900 dark:text-green-200",
  },
  medium: {
    label: "Medium",
    className:
      "border-amber-300 bg-amber-100 text-amber-800 dark:border-amber-700 dark:bg-amber-900 dark:text-amber-200",
  },
  low: {
    label: "Low",
    className:
      "border-gray-300 bg-gray-100 text-gray-800 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200",
  },
};

interface ConfidenceBadgeProps {
  confidence: Confidence;
}

export function ConfidenceBadge({ confidence }: ConfidenceBadgeProps) {
  const config = confidenceConfig[confidence] ?? {
    label: confidence,
    className: "",
  };
  return (
    <Badge variant="outline" className={config.className}>
      {config.label}
    </Badge>
  );
}
