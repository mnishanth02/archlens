import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { X } from "lucide-react";
import { useCreateScan } from "@/features/scans/hooks";
import type { RepoRef, ScanCreateRequest } from "@/types";

interface CreateScanDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateScanDialog({ open, onOpenChange }: CreateScanDialogProps) {
  const createScan = useCreateScan();

  // Common fields
  const [name, setName] = useState("");
  const [branch, setBranch] = useState("");

  // Project-wide tab
  const [projectKeysInput, setProjectKeysInput] = useState("");

  // Specific repos tab
  const [repoProjectKey, setRepoProjectKey] = useState("");
  const [repoSlug, setRepoSlug] = useState("");
  const [repoRefs, setRepoRefs] = useState<RepoRef[]>([]);

  // Options
  const [includeAiSummary, setIncludeAiSummary] = useState(false);
  const [maxParallelRepos, setMaxParallelRepos] = useState(4);

  // Active tab
  const [activeTab, setActiveTab] = useState<"project-wide" | "specific-repos">(
    "project-wide",
  );

  function resetForm() {
    setName("");
    setBranch("");
    setProjectKeysInput("");
    setRepoProjectKey("");
    setRepoSlug("");
    setRepoRefs([]);
    setIncludeAiSummary(false);
    setMaxParallelRepos(4);
    setActiveTab("project-wide");
  }

  function addRepoRef() {
    const pk = repoProjectKey.trim();
    const sl = repoSlug.trim();
    if (!pk || !sl) return;
    const already = repoRefs.some((r) => r.project_key === pk && r.slug === sl);
    if (already) return;
    setRepoRefs((prev) => [...prev, { project_key: pk, slug: sl }]);
    setRepoProjectKey("");
    setRepoSlug("");
  }

  function removeRepoRef(idx: number) {
    setRepoRefs((prev) => prev.filter((_, i) => i !== idx));
  }

  function buildRequest(): ScanCreateRequest {
    const req: ScanCreateRequest = {};
    if (name.trim()) req.name = name.trim();
    if (branch.trim()) req.branch = branch.trim();

    if (activeTab === "project-wide") {
      const keys = projectKeysInput
        .split(/[\s,]+/)
        .map((k) => k.trim())
        .filter(Boolean);
      if (keys.length > 0) req.project_keys = keys;
    } else {
      if (repoRefs.length > 0) req.repos = repoRefs;
    }

    req.options = {
      include_ai_summary: includeAiSummary,
      max_parallel_repos: maxParallelRepos,
    };

    return req;
  }

  function handleSubmit() {
    createScan.mutate(buildRequest(), {
      onSuccess: () => {
        resetForm();
        onOpenChange(false);
      },
    });
  }

  const canSubmit =
    activeTab === "project-wide"
      ? projectKeysInput.trim().length > 0
      : repoRefs.length > 0;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>New Scan</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* Name */}
          <div className="space-y-1.5">
            <Label htmlFor="scan-name">Name (optional)</Label>
            <Input
              id="scan-name"
              placeholder="e.g. Sprint 42 baseline"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>

          {/* Scan scope tabs */}
          <Tabs
            value={activeTab}
            onValueChange={(v) =>
              setActiveTab(v as "project-wide" | "specific-repos")
            }
          >
            <TabsList className="w-full">
              <TabsTrigger value="project-wide" className="flex-1">
                Project-wide
              </TabsTrigger>
              <TabsTrigger value="specific-repos" className="flex-1">
                Specific Repos
              </TabsTrigger>
            </TabsList>

            <TabsContent value="project-wide" className="space-y-1.5 pt-3">
              <Label htmlFor="project-keys">Project keys (comma-separated)</Label>
              <Input
                id="project-keys"
                placeholder="e.g. PROJ, TEAM, INFRA"
                value={projectKeysInput}
                onChange={(e) => setProjectKeysInput(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Scans all repositories under the specified Bitbucket projects.
              </p>
            </TabsContent>

            <TabsContent value="specific-repos" className="space-y-3 pt-3">
              <div className="flex gap-2">
                <div className="flex-1 space-y-1.5">
                  <Label htmlFor="repo-pk">Project key</Label>
                  <Input
                    id="repo-pk"
                    placeholder="PROJ"
                    value={repoProjectKey}
                    onChange={(e) => setRepoProjectKey(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && addRepoRef()}
                  />
                </div>
                <div className="flex-1 space-y-1.5">
                  <Label htmlFor="repo-slug">Repo slug</Label>
                  <Input
                    id="repo-slug"
                    placeholder="my-service"
                    value={repoSlug}
                    onChange={(e) => setRepoSlug(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && addRepoRef()}
                  />
                </div>
                <div className="flex items-end">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={addRepoRef}
                    disabled={!repoProjectKey.trim() || !repoSlug.trim()}
                  >
                    Add
                  </Button>
                </div>
              </div>

              {repoRefs.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {repoRefs.map((ref, idx) => (
                    <Badge key={idx} variant="secondary" className="gap-1">
                      {ref.project_key}/{ref.slug}
                      <button
                        type="button"
                        onClick={() => removeRepoRef(idx)}
                        className="ml-0.5 rounded-full hover:bg-secondary-foreground/20"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </Badge>
                  ))}
                </div>
              )}

              {repoRefs.length === 0 && (
                <p className="text-xs text-muted-foreground">
                  Add at least one repository to scan.
                </p>
              )}
            </TabsContent>
          </Tabs>

          {/* Branch override */}
          <div className="space-y-1.5">
            <Label htmlFor="scan-branch">Branch override (optional)</Label>
            <Input
              id="scan-branch"
              placeholder="e.g. main"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
            />
          </div>

          <Separator />

          {/* Options */}
          <div className="space-y-3">
            <p className="text-sm font-medium">Options</p>

            <div className="flex items-center justify-between">
              <div>
                <Label htmlFor="ai-summary">Include AI summary</Label>
                <p className="text-xs text-muted-foreground">
                  Generate natural-language summaries for each repo
                </p>
              </div>
              <Switch
                id="ai-summary"
                checked={includeAiSummary}
                onCheckedChange={setIncludeAiSummary}
              />
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label>Max parallel repos</Label>
                <span className="text-sm tabular-nums text-muted-foreground">
                  {maxParallelRepos}
                </span>
              </div>
              <Slider
                min={1}
                max={20}
                step={1}
                value={[maxParallelRepos]}
                onValueChange={([v]) => setMaxParallelRepos(v)}
              />
              <p className="text-xs text-muted-foreground">
                Higher values scan faster but consume more resources.
              </p>
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={!canSubmit || createScan.isPending}
          >
            {createScan.isPending ? "Creating…" : "Create scan"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
