import { z } from "zod";

const envSchema = z.object({
  VITE_API_BASE_URL: z.string().url().optional(),
});

const env = envSchema.parse(import.meta.env);

export const apiBaseUrl = env.VITE_API_BASE_URL ?? window.location.origin;
