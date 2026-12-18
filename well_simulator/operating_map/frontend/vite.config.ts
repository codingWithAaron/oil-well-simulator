import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Bundles the component into one JavaScript file and one CSS file. Python
// reads both from dist/ and hands them to Streamlit.
export default defineConfig({
  plugins: [react()],
  // React reads this variable, which does not exist in the browser.
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    lib: {
      entry: "src/index.tsx",
      formats: ["es"],
      fileName: () => "index.js",
      cssFileName: "index",
    },
  },
});
