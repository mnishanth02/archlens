import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useRetryScan } from "@/features/scans/hooks";
import { RotateCcw } from "lucide-react";

interface RetryButtonProps {
  scanId: string;
  failedCount: number;
}

export function RetryButton({ scanId, failedCount }: RetryButtonProps) {
  const retryScan = useRetryScan();

  if (failedCount === 0) return null;

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline" size="sm" disabled={retryScan.isPending}>
          <RotateCcw className="mr-2 h-4 w-4" />
          Retry {failedCount} failed
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Retry failed repositories?</AlertDialogTitle>
          <AlertDialogDescription>
            This will re-queue {failedCount} failed{" "}
            {failedCount === 1 ? "repository" : "repositories"} for scanning.
            Successfully scanned repositories will not be re-scanned.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            onClick={() => retryScan.mutate(scanId)}
            disabled={retryScan.isPending}
          >
            {retryScan.isPending ? "Retrying…" : "Retry"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
