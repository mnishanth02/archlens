import { useState } from "react";
import { toast } from "sonner";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Info } from "lucide-react";
import { downloadExport } from "@/features/graph/export";
import type { ExportScope, ExportFormat } from "@/types";

interface ExportModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Backend-supported filter params (already serialized). */
  currentFilters: Record<string, string>;
}

const SCOPE_OPTIONS: { value: ExportScope; label: string }[] = [
  { value: "nodes", label: "Nodes only" },
  { value: "edges", label: "Edges only" },
  { value: "graph", label: "Full subgraph" },
];

const FORMAT_OPTIONS: { value: ExportFormat; label: string }[] = [
  { value: "csv", label: "CSV" },
  { value: "json", label: "JSON" },
];

/**
 * Derives export params from the active filter state, mapped to the
 * correct backend param names per scope (ERRATA E7 — scope-aware).
 *
 * Backend contracts:
 *  - /export/nodes  → type, repo_id
 *  - /export/edges  → type, status, confidence
 *  - /export/graph  → root_node_id, depth, node_types, edge_types
 */
function deriveExportParams(
  scope: ExportScope,
  filters: Record<string, string>,
): Record<string, string> {
  const result: Record<string, string> = {};

  switch (scope) {
    case "nodes":
      // Backend expects `type` (singular), not `node_types`
      if (filters.node_types) result.type = filters.node_types;
      if (filters.repo_id) result.repo_id = filters.repo_id;
      break;
    case "edges":
      // Backend expects `type` (singular), not `edge_types`
      if (filters.edge_types) result.type = filters.edge_types;
      if (filters.status) result.status = filters.status;
      if (filters.confidence) result.confidence = filters.confidence;
      break;
    case "graph":
      if (filters.root_node_id) result.root_node_id = filters.root_node_id;
      if (filters.depth) result.depth = filters.depth;
      if (filters.node_types) result.node_types = filters.node_types;
      if (filters.edge_types) result.edge_types = filters.edge_types;
      break;
  }

  return result;
}

export function ExportModal({
  open,
  onOpenChange,
  currentFilters,
}: ExportModalProps) {
  const [scope, setScope] = useState<ExportScope>("graph");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const [isExporting, setIsExporting] = useState(false);

  const exportParams = deriveExportParams(scope, currentFilters);
  const hasFilters = Object.keys(currentFilters).length > 0;

  async function handleExport() {
    setIsExporting(true);
    try {
      await downloadExport(scope, format, exportParams);
      toast.success("Export downloaded");
      onOpenChange(false);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Export failed";
      toast.error(message);
      // Keep modal open on error
    } finally {
      setIsExporting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Export Graph Data</DialogTitle>
        </DialogHeader>

        <div className="space-y-6 py-2">
          {/* Active filters info */}
          {hasFilters && (
            <Alert>
              <Info className="h-4 w-4" />
              <AlertDescription>
                Export will apply your current graph filters.
              </AlertDescription>
            </Alert>
          )}

          {/* Scope */}
          <div className="space-y-2">
            <p className="text-sm font-medium">Scope</p>
            <RadioGroup
              value={scope}
              onValueChange={(val) => setScope(val as ExportScope)}
              className="flex flex-col gap-2"
            >
              {SCOPE_OPTIONS.map((opt) => (
                <div key={opt.value} className="flex items-center gap-2">
                  <RadioGroupItem
                    value={opt.value}
                    id={`scope-${opt.value}`}
                  />
                  <Label htmlFor={`scope-${opt.value}`}>{opt.label}</Label>
                </div>
              ))}
            </RadioGroup>
          </div>

          {/* Format */}
          <div className="space-y-2">
            <p className="text-sm font-medium">Format</p>
            <RadioGroup
              value={format}
              onValueChange={(val) => setFormat(val as ExportFormat)}
              className="flex flex-col gap-2"
            >
              {FORMAT_OPTIONS.map((opt) => (
                <div key={opt.value} className="flex items-center gap-2">
                  <RadioGroupItem
                    value={opt.value}
                    id={`format-${opt.value}`}
                  />
                  <Label htmlFor={`format-${opt.value}`}>{opt.label}</Label>
                </div>
              ))}
            </RadioGroup>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button onClick={handleExport} disabled={isExporting}>
            {isExporting ? "Exporting…" : "Export"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
