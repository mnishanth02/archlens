import { useQuery } from "@tanstack/react-query";
import { edgeDetailOptions } from "./queries";

export function useEdgeDetail(edgeId: string | null) {
  return useQuery(edgeDetailOptions(edgeId ?? ""));
}

export { useCurateEdge } from "./mutations";
