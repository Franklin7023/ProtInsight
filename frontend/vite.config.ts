import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "PROTINSIGHT_");
  const proxy = {
    "/api": env.PROTINSIGHT_API_TARGET || "http://127.0.0.1:8000",
  };

  return {
    plugins: [react()],
    build: {
      license: { fileName: "third-party-licenses.md" },
      rolldownOptions: { output: { postBanner: "/* Bundled licenses: /third-party-licenses.md */" } },
    },
    server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy },
    preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy },
  };
});
