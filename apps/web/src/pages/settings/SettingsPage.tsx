import { ApiError } from "@/lib/api";
import { useSettings } from "@/features/settings/hooks";
import { BitbucketConfigForm } from "@/components/settings/BitbucketConfigForm";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Info } from "lucide-react";

export function SettingsPage() {
  const { data: config, isLoading, isError, error } = useSettings();

  const isFirstSetup =
    isError && error instanceof ApiError && error.status === 404;

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Settings</h1>
          <p className="text-muted-foreground">
            Bitbucket connection and scan configuration.
          </p>
        </div>
        <Card>
          <CardHeader>
            <Skeleton className="h-6 w-48" />
          </CardHeader>
          <CardContent className="space-y-4">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </CardContent>
        </Card>
      </div>
    );
  }

  if (isError && !isFirstSetup) {
    return (
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Settings</h1>
        </div>
        <Alert variant="destructive">
          <AlertDescription>
            Failed to load settings:{" "}
            {error instanceof ApiError ? error.detail : "Unknown error"}
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="text-muted-foreground">
          Bitbucket connection and scan configuration.
        </p>
      </div>

      {isFirstSetup && (
        <Alert>
          <Info className="h-4 w-4" />
          <AlertDescription>
            No Bitbucket configuration found. Enter your connection details
            below to get started.
          </AlertDescription>
        </Alert>
      )}

      <BitbucketConfigForm
        config={isFirstSetup ? null : config ?? null}
        isFirstSetup={isFirstSetup}
      />
    </div>
  );
}
