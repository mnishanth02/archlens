import { useState, useCallback } from "react";
import { Search } from "lucide-react";
import {
  Command,
  CommandInput,
  CommandList,
  CommandEmpty,
  CommandGroup,
  CommandItem,
} from "@/components/ui/command";
import { Badge } from "@/components/ui/badge";
import { NODE_COLORS } from "@/lib/graph-transform";
import type { NodeOut, NodeType } from "@/types";

interface GraphSearchProps {
  rawQuery: string;
  onQueryChange: (q: string) => void;
  results: NodeOut[];
  isLoading: boolean;
  onSelect: (nodeId: string, nodeName: string) => void;
}

export function GraphSearch({
  rawQuery,
  onQueryChange,
  results,
  isLoading,
  onSelect,
}: GraphSearchProps) {
  const [open, setOpen] = useState(false);

  const handleSelect = useCallback(
    (nodeId: string) => {
      const node = results.find((r) => r.id === nodeId);
      onSelect(nodeId, node?.name ?? nodeId);
      setOpen(false);
      onQueryChange("");
    },
    [results, onSelect, onQueryChange],
  );

  return (
    <div className="relative w-full max-w-md">
      <Command
        shouldFilter={false}
        className="rounded-lg border shadow-sm"
      >
        <CommandInput
          placeholder="Search nodes…"
          value={rawQuery}
          onValueChange={(v) => {
            onQueryChange(v);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => {
            // Delay to allow click on item
            setTimeout(() => setOpen(false), 200);
          }}
        />
        {open && rawQuery.length >= 2 && (
          <CommandList>
            {isLoading && (
              <CommandEmpty>Searching…</CommandEmpty>
            )}
            {!isLoading && results.length === 0 && (
              <CommandEmpty>No nodes found.</CommandEmpty>
            )}
            {!isLoading && results.length > 0 && (
              <CommandGroup heading="Nodes">
                {results.map((node) => (
                  <CommandItem
                    key={node.id}
                    value={node.id}
                    onSelect={handleSelect}
                  >
                    <Search className="mr-2 h-4 w-4 text-muted-foreground" />
                    <span className="flex-1 truncate">{node.name}</span>
                    <Badge
                      variant="outline"
                      className="ml-2 text-xs"
                      style={{
                        borderColor:
                          NODE_COLORS[node.type as NodeType] ?? "#6b7280",
                        color:
                          NODE_COLORS[node.type as NodeType] ?? "#6b7280",
                      }}
                    >
                      {node.type}
                    </Badge>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        )}
      </Command>
    </div>
  );
}
