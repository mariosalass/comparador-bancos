import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Demo estática: sin proxy, sin backend, sin variables de entorno.
export default defineConfig({
  plugins: [react()],
  server: { port: 5180 },
  build: { sourcemap: false },
});
