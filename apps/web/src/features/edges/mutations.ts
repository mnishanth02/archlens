import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { toast } from "sonner";
import { edgeKeys } from "./queries";
import type { EdgeDetail, EdgeOut, EdgeCurationRequest } from "@/types";

export function useCurateEdge() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      edgeId,
      body,
    }: {
      edgeId: string;
      body: EdgeCurationRequest;
    }) => api.patch<EdgeOut>(`/api/v1/edges/${edgeId}`, body),
    onMutate: async ({ edgeId, body }) => {
      await queryClient.cancelQueries({ queryKey: edgeKeys.detail(edgeId) });
      const snapshot = queryClient.getQueryData<EdgeDetail>(
        edgeKeys.detail(edgeId),
      );
      if (snapshot) {
        queryClient.setQueryData<EdgeDetail>(edgeKeys.detail(edgeId), {
          ...snapshot,
          status: body.status,
          curation_note: body.note !== undefined ? body.note : snapshot.curation_note,
        });
      }
      return { snapshot, edgeId };
    },
    onError: (error, _variables, context) => {
      if (context?.snapshot) {
        queryClient.setQueryData(edgeKeys.detail(context.edgeId), context.snapshot);
      }
      const message =
        error instanceof ApiError ? error.detail : "Failed to update edge";
      toast.error(message);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["graph"] });
      toast.success("Edge curated successfully");
    },
    onSettled: (_data, _error, _variables, context) => {
      if (context?.edgeId) {
        queryClient.invalidateQueries({
          queryKey: edgeKeys.detail(context.edgeId),
        });
      }
    },
  });
}
