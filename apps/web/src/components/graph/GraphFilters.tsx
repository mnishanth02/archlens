import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { NODE_COLORS, LINK_STATUS_COLORS } from "@/lib/graph-transform";
import {
  ALL_NODE_TYPES,
  ALL_EDGE_TYPES,
  ALL_EDGE_STATUSES,
  ALL_CONFIDENCES,
  toggleSetItem,
} from "@/features/graph/state";
import type { GraphFilterState } from "@/types/graph";

interface GraphFiltersProps {
  filters: GraphFilterState;
  onUpdateFilter: <K extends keyof GraphFilterState>(
    key: K,
    value: GraphFilterState[K],
  ) => void;
  onReset: () => void;
}

export function GraphFilters({
  filters,
  onUpdateFilter,
  onReset,
}: GraphFiltersProps) {
  return (
    <div className="flex h-full w-56 flex-col gap-2 overflow-y-auto border-r p-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">Filters</h3>
        <Button variant="ghost" size="sm" onClick={onReset}>
          Reset
        </Button>
      </div>

      <Accordion
        type="multiple"
        defaultValue={["node-types", "edge-types", "edge-status", "confidence", "depth"]}
        className="w-full"
      >
        {/* ── Node Types ───────────────────────── */}
        <AccordionItem value="node-types">
          <AccordionTrigger className="text-xs font-medium">
            Node Types
          </AccordionTrigger>
          <AccordionContent>
            <div className="flex flex-col gap-2">
              {ALL_NODE_TYPES.map((t) => (
                <label
                  key={t}
                  className="flex cursor-pointer items-center gap-2 text-xs"
                >
                  <Checkbox
                    checked={filters.nodeTypes.has(t)}
                    onCheckedChange={() =>
                      onUpdateFilter(
                        "nodeTypes",
                        toggleSetItem(filters.nodeTypes, t),
                      )
                    }
                  />
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: NODE_COLORS[t] }}
                  />
                  {t}
                </label>
              ))}
            </div>
          </AccordionContent>
        </AccordionItem>

        {/* ── Edge Types ───────────────────────── */}
        <AccordionItem value="edge-types">
          <AccordionTrigger className="text-xs font-medium">
            Edge Types
          </AccordionTrigger>
          <AccordionContent>
            <div className="flex flex-col gap-2">
              {ALL_EDGE_TYPES.map((t) => (
                <label
                  key={t}
                  className="flex cursor-pointer items-center gap-2 text-xs"
                >
                  <Checkbox
                    checked={filters.edgeTypes.has(t)}
                    onCheckedChange={() =>
                      onUpdateFilter(
                        "edgeTypes",
                        toggleSetItem(filters.edgeTypes, t),
                      )
                    }
                  />
                  {t}
                </label>
              ))}
            </div>
          </AccordionContent>
        </AccordionItem>

        {/* ── Edge Status ──────────────────────── */}
        <AccordionItem value="edge-status">
          <AccordionTrigger className="text-xs font-medium">
            Edge Status
          </AccordionTrigger>
          <AccordionContent>
            <div className="flex flex-col gap-2">
              {ALL_EDGE_STATUSES.map((s) => (
                <label
                  key={s}
                  className="flex cursor-pointer items-center gap-2 text-xs"
                >
                  <Checkbox
                    checked={filters.edgeStatuses.has(s)}
                    onCheckedChange={() =>
                      onUpdateFilter(
                        "edgeStatuses",
                        toggleSetItem(filters.edgeStatuses, s),
                      )
                    }
                  />
                  <span
                    className="inline-block h-0.5 w-4"
                    style={{
                      backgroundColor: LINK_STATUS_COLORS[s],
                    }}
                  />
                  {s}
                </label>
              ))}
            </div>
          </AccordionContent>
        </AccordionItem>

        {/* ── Confidence ───────────────────────── */}
        <AccordionItem value="confidence">
          <AccordionTrigger className="text-xs font-medium">
            Confidence
          </AccordionTrigger>
          <AccordionContent>
            <div className="flex flex-col gap-2">
              {ALL_CONFIDENCES.map((c) => (
                <label
                  key={c}
                  className="flex cursor-pointer items-center gap-2 text-xs"
                >
                  <Checkbox
                    checked={filters.confidences.has(c)}
                    onCheckedChange={() =>
                      onUpdateFilter(
                        "confidences",
                        toggleSetItem(filters.confidences, c),
                      )
                    }
                  />
                  {c}
                </label>
              ))}
            </div>
          </AccordionContent>
        </AccordionItem>

        {/* ── Depth ────────────────────────────── */}
        <AccordionItem value="depth">
          <AccordionTrigger className="text-xs font-medium">
            Depth
          </AccordionTrigger>
          <AccordionContent>
            <div className="flex gap-2">
              {([1, 2, 3] as const).map((d) => (
                <Button
                  key={d}
                  variant={filters.depth === d ? "default" : "outline"}
                  size="sm"
                  className="h-7 w-9 text-xs"
                  onClick={() => onUpdateFilter("depth", d)}
                >
                  {d}
                </Button>
              ))}
            </div>
          </AccordionContent>
        </AccordionItem>
      </Accordion>
    </div>
  );
}
