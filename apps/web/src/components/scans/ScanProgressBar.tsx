import { Progress } from "@/components/ui/progress";

interface ScanProgressBarProps {
  total: number;
  scanned: number;
  failed: number;
}

export function ScanProgressBar({ total, scanned, failed }: ScanProgressBarProps) {
  const percentage = total > 0 ? Math.round(((scanned + failed) / total) * 100) : 0;

  return (
    <div className="space-y-1">
      <Progress value={percentage} className="h-2" />
      <p className="text-xs text-muted-foreground">
        {scanned + failed}/{total} repos ({scanned} succeeded, {failed} failed)
      </p>
    </div>
  );
}
