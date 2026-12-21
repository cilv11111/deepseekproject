/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  css: {
    // 使用 postcss.config.mjs 里的 @tailwindcss/postcss。
    // 不用 @tailwindcss/vite：该插件在 Vite 8 的 dev 模式下不生成工具类
    // （生产构建正常），改为 PostCSS 后 dev/build 行为一致。
    postcss: "./postcss.config.mjs",
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
    css: true,
  },
});
