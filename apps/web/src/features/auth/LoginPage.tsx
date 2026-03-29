import { useState, type FormEvent } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "./useAuth";
import { ApiError } from "@/lib/api";

interface LocationState {
  from?: { pathname: string };
}

export function LoginPage() {
  const [rawToken, setRawToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isPending, setIsPending] = useState(false);
  const { exchangeToken } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as LocationState)?.from?.pathname ?? "/scans";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!rawToken.trim()) return;

    setIsPending(true);
    setError(null);

    try {
      await exchangeToken(rawToken.trim());
      void navigate(from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError("Connection failed. Check that the API is reachable.");
      }
    } finally {
      setIsPending(false);
    }
  }

  return (
    <div className="flex min-h-svh items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-2xl">ArchLens</CardTitle>
          <CardDescription>
            Enter your Bitbucket personal access token to connect.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <Input
              id="token"
              type="password"
              placeholder="Bitbucket PAT"
              value={rawToken}
              onChange={(e) => setRawToken(e.target.value)}
              disabled={isPending}
              autoComplete="current-password"
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={isPending || !rawToken.trim()}>
              {isPending ? "Connecting…" : "Connect"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
