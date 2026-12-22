import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, searchForWorkspaceRoot } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, path.resolve(import.meta.dirname, ".."), "");
  // Carpeta del logo de empresa opcional (src/lib/companyLogo.ts): la raíz del repo, o
  // BRANDING_DIR en Docker (montada en desarrollo, copiada al compilar la imagen).
  const brandingDir = process.env.BRANDING_DIR ?? path.resolve(import.meta.dirname, "..");
  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@branding": brandingDir,
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
    server: {
      host: true,
      port: 5173,
      // Solo los dos logos de fuera del proyecto, no el resto de la raíz (ni .env).
      fs: {
        allow: [
          searchForWorkspaceRoot(process.cwd()),
          path.join(brandingDir, "logo-light.png"),
          path.join(brandingDir, "logo-dark.png"),
        ],
      },
      proxy: {
        "/api": {
          target: env.VITE_API_PROXY_TARGET ?? "http://localhost:8000",
          changeOrigin: true,
        },
      },
    },
  };
});
