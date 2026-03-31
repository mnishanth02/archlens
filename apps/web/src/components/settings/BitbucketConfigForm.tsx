import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Loader2 } from "lucide-react";
import type { BitbucketConfigRead, BitbucketConfigUpdate } from "@/types";
import { useSaveSettings } from "@/features/settings/mutations";
import { ConnectionTestButton } from "./ConnectionTestButton";

const settingsSchema = z.object({
  base_url: z.string().url("Must be a valid URL"),
  username: z.string().min(1, "Username is required"),
  pat: z.string(),
  verify_ssl: z.boolean(),
});

type SettingsFormValues = z.infer<typeof settingsSchema>;

interface BitbucketConfigFormProps {
  config: BitbucketConfigRead | null;
  isFirstSetup: boolean;
}

export function BitbucketConfigForm({
  config,
  isFirstSetup,
}: BitbucketConfigFormProps) {
  const saveSettings = useSaveSettings();

  const form = useForm<SettingsFormValues>({
    resolver: zodResolver(
      isFirstSetup
        ? settingsSchema.refine((data) => data.pat.length > 0, {
            message: "PAT is required for initial setup",
            path: ["pat"],
          })
        : settingsSchema,
    ),
    defaultValues: {
      base_url: config?.base_url ?? "",
      username: config?.username ?? "",
      pat: "",
      verify_ssl: config?.verify_ssl ?? true,
    },
  });

  useEffect(() => {
    if (config) {
      form.reset({
        base_url: config.base_url,
        username: config.username,
        pat: "",
        verify_ssl: config.verify_ssl ?? true,
      });
    }
  }, [config, form]);

  function onSubmit(values: SettingsFormValues) {
    const payload: BitbucketConfigUpdate = {
      base_url: values.base_url,
      username: values.username,
      verify_ssl: values.verify_ssl,
    };
    if (values.pat) {
      payload.pat = values.pat;
    }
    saveSettings.mutate(payload);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Bitbucket Server Configuration</CardTitle>
        <CardDescription>
          Configure your Bitbucket Data Center connection settings.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
            <FormField
              control={form.control}
              name="base_url"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Base URL</FormLabel>
                  <FormControl>
                    <Input
                      placeholder="https://bitbucket.example.com"
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    The base URL of your Bitbucket Data Center instance.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="username"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Username</FormLabel>
                  <FormControl>
                    <Input placeholder="bitbucket-username" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="pat"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Personal Access Token</FormLabel>
                  <FormControl>
                    <Input
                      type="password"
                      placeholder={config?.pat_masked ?? "Enter your PAT"}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    {isFirstSetup
                      ? "Required for initial setup."
                      : "Leave empty to keep the existing token."}
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="verify_ssl"
              render={({ field }) => (
                <FormItem className="flex items-center justify-between rounded-lg border p-4">
                  <div className="space-y-0.5">
                    <FormLabel className="text-base">Verify SSL</FormLabel>
                    <FormDescription>
                      Verify SSL certificates when connecting.
                    </FormDescription>
                  </div>
                  <FormControl>
                    <Switch
                      checked={field.value}
                      onCheckedChange={field.onChange}
                    />
                  </FormControl>
                </FormItem>
              )}
            />
            <div className="flex items-center gap-4">
              <Button type="submit" disabled={saveSettings.isPending}>
                {saveSettings.isPending && (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                )}
                {saveSettings.isPending ? "Saving…" : "Save Settings"}
              </Button>
              <ConnectionTestButton
                getFormValues={() => form.getValues()}
                disabled={saveSettings.isPending}
              />
            </div>
          </form>
        </Form>
      </CardContent>
    </Card>
  );
}
