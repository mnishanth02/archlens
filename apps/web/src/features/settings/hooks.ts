import { useQuery } from "@tanstack/react-query";
import { bitbucketConfigQuery } from "./queries";

export function useSettings() {
  return useQuery(bitbucketConfigQuery());
}

export { useSaveSettings, useTestConnection } from "./mutations";
