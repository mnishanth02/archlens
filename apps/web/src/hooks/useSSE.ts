import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { createScanSSE } from "@/lib/sse";

export interface SSEState {
  connected: boolean;
  degraded: boolean;
  error: string | null;
}

export function useSSE(scanId: string | null): SSEState {
  const queryClient = useQueryClient();
  const [state, setState] = useState<SSEState>({
    connected: false,
    degraded: false,
    error: null,
  });
  const cleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (!scanId) {
      setState({ connected: false, degraded: false, error: null });
      return;
    }

    let failCount = 0;

    const cleanup = createScanSSE(scanId, {
      onOpen: () => {
        failCount = 0;
        setState({ connected: true, degraded: false, error: null });
      },
      onEvent: (eventType) => {
        // Update scan detail cache
        if (
          eventType === "scan.updated" ||
          eventType === "scan.completed" ||
          eventType === "scan.failed"
        ) {
          queryClient.invalidateQueries({
            queryKey: ["scans", "detail", scanId],
          });
        }
        // Update repo statuses cache (invalidation per errata E1)
        if (eventType === "repo.updated") {
          queryClient.invalidateQueries({
            queryKey: ["scans", "detail", scanId, "repos"],
          });
        }
        // Invalidate scan list on completion/failure
        if (
          eventType === "scan.completed" ||
          eventType === "scan.failed"
        ) {
          queryClient.invalidateQueries({
            queryKey: ["scans", "list"],
          });
        }
      },
      onError: (error) => {
        failCount += 1;
        setState({
          connected: false,
          degraded: failCount >= 3,
          error: error.message,
        });
      },
    });

    cleanupRef.current = cleanup;

    return () => {
      cleanup();
      cleanupRef.current = null;
    };
  }, [scanId, queryClient]);

  return state;
}
