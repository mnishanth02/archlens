import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

export default tseslint.config(
  // Ignore built artifacts
  { ignores: ["dist", "coverage", "node_modules"] },

  // Base JS recommended rules
  js.configs.recommended,

  // TypeScript strict recommended rules
  ...tseslint.configs.recommendedTypeChecked,

  // TypeScript language options (required for type-checked rules)
  {
    languageOptions: {
      parserOptions: {
        project: ["./tsconfig.app.json", "./tsconfig.node.json"],
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },

  // React-specific rules
  {
    files: ["**/*.{ts,tsx}"],
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    languageOptions: {
      globals: {
        ...globals.browser,
      },
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": [
        "warn",
        { allowConstantExport: true },
      ],
      // These are covered by TypeScript strict mode; redundant in TS projects
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },

  // Relax type-checked rules for config files that don't have full TS types
  {
    files: ["*.config.ts", "*.config.mjs", "*.config.js"],
    extends: [tseslint.configs.disableTypeChecked],
  },
);
