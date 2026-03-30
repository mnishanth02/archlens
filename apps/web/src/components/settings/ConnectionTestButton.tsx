import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Loader2, CheckCircle2, XCircle } from "lucide-react";
import { useTestConnection } from "@/features/settings/mutations";
import type { BitbucketTestResponse } from "@/types";

interface ConnectionTestButtonProps {
  getFormValues: () => {
    base_url: string;
    username: string;
    pat: string;
    verify_ssl: boolean;
  };
  disabled?: boolean;
}

export function ConnectionTestButton({
  getFormValues,
  disabled,
}: ConnectionTestButtonProps) {
  const testConnection = useTestConnection();
  const [result, setResult] = useState<BitbucketTestResponse | null>(null);

  function handleTest() {
    const values = getFormValues();
    if (!values.pat) {
      setResult({
        success: false,
        error: "A PAT is required to test the connection.",
      });
      return;
    }
    setResult(null);
    testConnection.mutate(
      {
        base_url: values.base_url,
        username: values.username,
        pat: values.pat,
        verify_ssl: values.verify_ssl,
      },
      {
        onSuccess: (data) => setResult(data),
        onError: (err) =>
          setResult({
            success: false,
            error: err instanceof Error ? err.message : "Test failed",
          }),
      },
    );
  }

  return (
    <div className="space-y-3">
      <Button
        type="button"
        variant="outline"
        onClick={handleTest}
        disabled={disabled || testConnection.isPending}
      >
        {testConnection.isPending && (
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
        )}
        {testConnection.isPending ? "Testing…" : "Test Connection"}
      </Button>
      {result && (
        <Alert variant={result.success ? "default" : "destructive"}>
          {result.success ? (
            <CheckCircle2 className="h-4 w-4" />
          ) : (
            <XCircle className="h-4 w-4" />
          )}
          <AlertTitle>
            {result.success ? "Connection Successful" : "Connection Failed"}
          </AlertTitle>
          <AlertDescription>
            {result.success && result.server_version && (
              <span>
                Server version:{" "}
                <Badge variant="secondary">{result.server_version}</Badge>
              </span>
            )}
            {result.error && <span>{result.error}</span>}
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
