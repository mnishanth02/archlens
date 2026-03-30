import { getToken } from "@/features/auth/tokenStore";

export async function downloadExport(
  scope: "nodes" | "edges" | "graph",
  format: "csv" | "json",
  filters: Record<string, string>,
): Promise<void> {
  const base = import.meta.env.VITE_API_BASE_URL ?? window.location.origin;
  const params = new URLSearchParams({ format, ...filters });
  const url = `${base}/api/v1/export/${scope}?${params.toString()}`;

  const token = getToken();
  const response = await fetch(url, {
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });

  if (!response.ok) {
    throw new Error(`Export failed: ${response.status} ${response.statusText}`);
  }

  const blob = await response.blob();
  const date = new Date().toISOString().slice(0, 10);
  const filename = `archlens-${scope}-${date}.${format}`;

  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
}
