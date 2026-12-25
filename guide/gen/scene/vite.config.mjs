import { resolve } from "node:path";

// The page the guide's 3D pictures are drawn on. Its map view, players and routes are
// gibhub's own, taken from the checkout GIBHUB names, so the pictures look like the
// timelapse does.
const web = resolve(process.env.GIBHUB ?? resolve(import.meta.dirname, "../../../../gibhub"), "web");

export default {
  root: import.meta.dirname,
  base: "./",
  logLevel: "error",
  resolve: {
    alias: [
      { find: "@gibhub", replacement: resolve(web, "src") },
      // The page's own import; gibhub's files find theirs, which is the same one.
      {
        find: /^three$/,
        replacement: resolve(web, "node_modules/three/build/three.module.js"),
      },
    ],
  },
  build: {
    outDir: process.env.SCENE_OUT,
    emptyOutDir: true,
    chunkSizeWarningLimit: 4000,
  },
};
