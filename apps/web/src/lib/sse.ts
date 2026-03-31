import { getToken } from "@/features/auth/tokenStore";
import { apiBaseUrl } from "@/lib/env";

export interface SSEHandlers {
  onEvent: (eventType: string, data: unknown) => void;
  onError?: (error: Error) => void;
  onOpen?: () => void;
}

export function createScanSSE(
  scanId: string,
  handlers: SSEHandlers,
): () => void {
  const abortController = new AbortController();
  let reconnectDelay = 1000;
  const MAX_DELAY = 30_000;
  let stopped = false;

  async function connect(): Promise<void> {
    if (stopped) return;

    const token = getToken();
    const url = `${apiBaseUrl}/api/v1/scans/${scanId}/events`;

    try {
      const response = await fetch(url, {
        headers: {
          Authorization: token ? `Bearer ${token}` : "",
          Accept: "text/event-stream",
        },
        signal: abortController.signal,
      });

      if (!response.ok) {
        throw new Error(
          `SSE connection failed: ${response.status} ${response.statusText}`,
        );
      }

      if (!response.body) {
        throw new Error("SSE response has no body");
      }

      handlers.onOpen?.();
      reconnectDelay = 1000; // reset on successful connection

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "message";
      let currentData = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done || stopped) break;

        buffer += decoder.decode(value, { stream: true });
        // Normalize CRLF/CR to LF per SSE spec
        buffer = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (line.startsWith("event:")) {
            currentEvent = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            currentData +=
              (currentData ? "\n" : "") + line.slice(5).trim();
          } else if (line === "" && currentData) {
            try {
              const parsed: unknown = JSON.parse(currentData);
              handlers.onEvent(currentEvent, parsed);
            } catch {
              handlers.onEvent(currentEvent, currentData);
            }
            currentEvent = "message";
            currentData = "";
          }
        }
      }
    } catch (err) {
      if (stopped || abortController.signal.aborted) return;
      handlers.onError?.(
        err instanceof Error ? err : new Error(String(err)),
      );
    }

    // Reconnect with exponential backoff
    if (!stopped) {
      await new Promise((resolve) => setTimeout(resolve, reconnectDelay));
      reconnectDelay = Math.min(reconnectDelay * 2, MAX_DELAY);
      void connect();
    }
  }

  void connect();

  return () => {
    stopped = true;
    abortController.abort();
  };
}
