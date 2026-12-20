import { defineConfig } from "vite";
import { resolve } from "path";

export default defineConfig({
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    // Rust derleme çıktıları (target/) izlenmesin: Windows'ta kilitli
    // dosyalar EBUSY hatasıyla Vite'ı düşürebiliyor.
    watch: {
      ignored: ["**/src-tauri/**"],
    },
  },
  envPrefix: ["VITE_", "TAURI_"],
  build: {
    target: "ES2022",
    rollupOptions: {
      input: {
        main: resolve(__dirname, "index.html"),
        overlay: resolve(__dirname, "overlay.html"),
        recctl: resolve(__dirname, "recctl.html"),
      },
    },
  },
});
