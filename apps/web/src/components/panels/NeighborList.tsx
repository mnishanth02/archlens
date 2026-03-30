import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import type { NodeOut, EdgeOut } from "@/types";

interface NeighborItem {
  node: NodeOut;
  edge: EdgeOut;
}

interface NeighborListProps {
  rootNodeId: string;
  nodes: NodeOut[];
  edges: EdgeOut[];
  onNavigate: (nodeId: string) => void;
}

export function NeighborList({
  rootNodeId,
  nodes,
  edges,
  onNavigate,
}: NeighborListProps) {
  const nodeMap = new Map(nodes.map((n) => [n.id, n]));

  // Incoming: edges where target_id === rootNodeId → source is the neighbor
  const incoming: NeighborItem[] = [];
  // Outgoing: edges where source_id === rootNodeId → target is the neighbor
  const outgoing: NeighborItem[] = [];

  for (const edge of edges) {
    if (edge.target_id === rootNodeId) {
      const node = nodeMap.get(edge.source_id);
      if (node) incoming.push({ node, edge });
    } else if (edge.source_id === rootNodeId) {
      const node = nodeMap.get(edge.target_id);
      if (node) outgoing.push({ node, edge });
    }
  }

  if (incoming.length === 0 && outgoing.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">No neighbors found.</p>
    );
  }

  return (
    <ScrollArea className="h-[400px]">
      <div className="space-y-4">
        {outgoing.length > 0 && (
          <NeighborSection
            title="Outgoing"
            items={outgoing}
            onNavigate={onNavigate}
          />
        )}
        {outgoing.length > 0 && incoming.length > 0 && <Separator />}
        {incoming.length > 0 && (
          <NeighborSection
            title="Incoming"
            items={incoming}
            onNavigate={onNavigate}
          />
        )}
      </div>
    </ScrollArea>
  );
}

function NeighborSection({
  title,
  items,
  onNavigate,
}: {
  title: string;
  items: NeighborItem[];
  onNavigate: (nodeId: string) => void;
}) {
  return (
    <div className="space-y-1">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {title} ({items.length})
      </p>
      {items.map(({ node, edge }) => (
        <button
          key={`${edge.id}-${node.id}`}
          onClick={() => onNavigate(node.id)}
          className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-sm hover:bg-accent hover:text-accent-foreground"
        >
          <span className="min-w-0 flex-1 truncate font-medium">
            {node.name}
          </span>
          <Badge variant="outline" className="shrink-0 text-xs">
            {node.type}
          </Badge>
          <Badge variant="outline" className="shrink-0 text-xs text-muted-foreground">
            {edge.type}
          </Badge>
          <Badge variant="outline" className="shrink-0 text-xs text-muted-foreground">
            {edge.confidence}
          </Badge>
        </button>
      ))}
    </div>
  );
}
