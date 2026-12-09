import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";
import { defineConfig, type Plugin } from "vite";

// This page can call into Python, so the shipped build only runs its own
// scripts. Dev mode skips the policy: Vite's live reload injects inline code.
// 'unsafe-eval': pywebview builds its Python bridge with `new Function`, which
// WebKitGTK (Linux) refuses without it.
const CSP =
  "default-src 'self'; img-src 'self' https: data:; script-src 'self' 'unsafe-eval'; " +
  "style-src 'self' 'unsafe-inline'; connect-src 'self'";

function contentSecurityPolicy(): Plugin {
  return {
    name: "content-security-policy",
    apply: "build",
    transformIndexHtml: (html) =>
      html.replace("<head>", `<head>\n    <meta http-equiv="Content-Security-Policy" content="${CSP}">`),
  };
}

export default defineConfig({
  plugins: [tailwindcss(), svelte(), contentSecurityPolicy()],
  // $assets: the app icon shared with the Python side (tray, window icon).
  resolve: { alias: { $lib: path.resolve("./src/lib"), $assets: path.resolve("../assets") } },
  // Relative asset paths: pywebview serves the folder from a random port.
  base: "./",
  build: {
    outDir: "dist", // committed: running from source needs no Node.js
    emptyOutDir: true,
    chunkSizeWarningLimit: 1000,
  },
  server: { port: 5173, strictPort: true, fs: { allow: [".", "../assets"] } },
});
