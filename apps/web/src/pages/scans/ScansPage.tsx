import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ScanTable } from "@/components/scans/ScanTable";
import { CreateScanDialog } from "@/components/scans/CreateScanDialog";
import { ScanDetailSheet } from "@/components/scans/ScanDetailSheet";
import { Plus } from "lucide-react";

export function ScansPage() {
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [selectedScanId, setSelectedScanId] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Scans</h1>
          <p className="text-muted-foreground">
            Manage repository architecture scans.
          </p>
        </div>
        <Button onClick={() => setCreateDialogOpen(true)}>
          <Plus className="mr-2 h-4 w-4" />
          New Scan
        </Button>
      </div>

      <ScanTable onSelectScan={setSelectedScanId} />

      <CreateScanDialog
        open={createDialogOpen}
        onOpenChange={setCreateDialogOpen}
      />

      <ScanDetailSheet
        scanId={selectedScanId}
        onClose={() => setSelectedScanId(null)}
      />
    </div>
  );
}
