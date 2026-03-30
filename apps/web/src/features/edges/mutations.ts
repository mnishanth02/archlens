import { useMutation, useQueryClient } from "@tanstack/react-query";
import { client } from "@/lib/api-client";
import { ApiError } from "@/lib/api-error";
import { toast } from "sonner";
import { edgeKeys } from "./queries";
import type { EdgeCurationRequest } from "@/types";
import type { components } from "@archlens/api-client";

type EdgeDetailFromApi = components["schemas"]["EdgeDetail"];

export function useCurateEdge() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      edgeId,
      body,
    }: {
      edgeId: string;
      body: EdgeCurationRequest;
    }) => {
      const { data, error, response } = await client.PATCH("/api/v1/edges/{edge_id}", {
        params: { path: { edge_id: edgeId } },
        body,
      });
      if (error) {
        throw new ApiError(response.status, (error as { detail?: string })?.detail ?? response.statusText, error);
      }
      return data;
    },
    onMutate: async ({ edgeId, body }) => {
      await queryClient.cancelQueries({ queryKey: edgeKeys.detail(edgeId) });
      const snapshot = queryClient.getQueryData<EdgeDetailFromApi>(
        edgeKeys.detail(edgeId),
      );
      if (snapshot) {
        queryClient.setQueryData<EdgeDetailFromApi>(edgeKeys.detail(edgeId), {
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
      void queryClient.invalidateQueries({ queryKey: ["graph"] });
      toast.success("Edge curated successfully");
    },
    onSettled: (_data, _error, _variables, context) => {
      if (context?.edgeId) {
        void queryClient.invalidateQueries({
          queryKey: edgeKeys.detail(context.edgeId),
        });
      }
    },
  });
}
