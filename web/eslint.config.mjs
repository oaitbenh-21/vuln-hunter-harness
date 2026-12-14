import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([
    ".next/**",
    "node_modules/**",
    ".opencode/**",
    "scripts/**",
    "data/**",
    "results/**",
    "logs/**",
    "out/**",
    "build/**",
    "wordlists/**",
    "next-env.d.ts",
  ]),
  {
    rules: {
      "@typescript-eslint/no-explicit-any": "warn",
      // Standard async fetch-on-mount (setState after an await) is correct and
      // idiomatic; the React Hooks plugin's heuristic over-triggers here.
      "react-hooks/set-state-in-effect": "warn",
    },
  },
]);

export default eslintConfig;
