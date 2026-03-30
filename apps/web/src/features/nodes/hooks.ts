import { useQuery } from "@tanstack/react-query";
import { nodeDetailOptions, nodeNeighborsOptions } from "./queries";

export function useNodeDetail(nodeId: string | null) {
  return useQuery(nodeDetailOptions(nodeId ?? ""));
}

export function useNodeNeighbors(
  nodeId: string | null,
  params?: Record<string, string>,
) {
  return useQuery(nodeNeighborsOptions(nodeId ?? "", params));
}
