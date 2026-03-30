import { useState } from "react";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { useCurateEdge } from "@/features/edges/hooks";
import type { EdgeStatus } from "@/types";

const NOTE_MAX_LEN = 2000;

interface CurationControlsProps {
  edgeId: string;
  currentStatus: EdgeStatus;
  currentNote: string | null;
}

export function CurationControls({
  edgeId,
  currentStatus,
  currentNote,
}: CurationControlsProps) {
  const [status, setStatus] = useState<EdgeStatus>(currentStatus);
  const [note, setNote] = useState(currentNote ?? "");
  const [showRejectDialog, setShowRejectDialog] = useState(false);

  const { mutate, isPending } = useCurateEdge();

  const hasChanges =
    status !== currentStatus || note !== (currentNote ?? "");

  function handleSave() {
    if (status === "rejected") {
      setShowRejectDialog(true);
    } else {
      submitCuration();
    }
  }

  function submitCuration() {
    mutate({
      edgeId,
      body: { status, note: note || undefined },
    });
    setShowRejectDialog(false);
  }

  return (
    <div className="space-y-4">
      {/* Status radio group */}
      <div className="space-y-2">
        <p className="text-sm font-medium">Status</p>
        <RadioGroup
          value={status}
          onValueChange={(val) => setStatus(val as EdgeStatus)}
          className="flex flex-col gap-2"
        >
          <div className="flex items-center gap-2">
            <RadioGroupItem value="discovered" id="status-discovered" />
            <Label htmlFor="status-discovered">Discovered</Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioGroupItem value="confirmed" id="status-confirmed" />
            <Label htmlFor="status-confirmed">Confirm</Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioGroupItem value="rejected" id="status-rejected" />
            <Label htmlFor="status-rejected">Reject</Label>
          </div>
        </RadioGroup>
      </div>

      {/* Note textarea */}
      <div className="space-y-1">
        <Label htmlFor="curation-note">Note</Label>
        <Textarea
          id="curation-note"
          value={note}
          onChange={(e) => setNote(e.target.value.slice(0, NOTE_MAX_LEN))}
          placeholder="Optional curation note…"
          rows={3}
          className="resize-none"
        />
        <p className="text-right text-xs text-muted-foreground">
          {note.length}/{NOTE_MAX_LEN}
        </p>
      </div>

      {/* Save button */}
      <Button
        onClick={handleSave}
        disabled={!hasChanges || isPending}
        className="w-full"
      >
        {isPending ? "Saving…" : "Save"}
      </Button>

      {/* Reject confirmation */}
      <AlertDialog open={showRejectDialog} onOpenChange={setShowRejectDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Reject this edge?</AlertDialogTitle>
            <AlertDialogDescription>
              Marking this edge as rejected will hide it from the default graph
              view. You can reverse this later.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={submitCuration}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              Reject
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
