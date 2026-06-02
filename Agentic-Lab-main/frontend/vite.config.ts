import { resolve } from "path";
import { defineConfig } from "vite";

export default defineConfig({
  envDir: resolve(__dirname, ".."),
  server: {
    host: true,
    port: 5173,
  },
  preview: {
    host: true,
    port: 3000,
  },
  build: {
    outDir: "dist",
    target: "es2022",
    sourcemap: false,
    rollupOptions: {
      input: {
        main: resolve(__dirname, "index.html"),
        demo: resolve(__dirname, "demo.html"),
      },
    },
  },
});
