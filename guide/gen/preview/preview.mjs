// Shows article.md as gibhub draws it, with gibhub's own article component, on this
// machine alone: node gen/preview/preview.mjs [port]. GIBHUB names the checkout.
import { createRequire } from "node:module";
import { readFile } from "node:fs/promises";
import { basename, join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const web = resolve(process.env.GIBHUB ?? resolve(import.meta.dirname, "../../../../gibhub"), "web");
const guide = resolve(import.meta.dirname, "../..");
const port = Number(process.argv[2] ?? 4179);
const require = createRequire(join(web, "package.json"));
const load = (name) => import(pathToFileURL(require.resolve(name)));

const { createServer } = await load("vite");
const { default: react } = await load("@vitejs/plugin-react");
const { default: tailwindcss } = await load("@tailwindcss/vite");

const files = {
  name: "guide-files",
  configureServer(server) {
    server.middlewares.use(async (req, res, next) => {
      const path = new URL(req.url, "http://x").pathname;
      const file =
        path === "/article.md"
          ? join(guide, "article.md")
          : path.startsWith("/api/articles/images/")
            ? join(guide, "images", basename(path))
            : null;
      if (!file) return next();
      try {
        const data = await readFile(file);
        res.setHeader(
          "Content-Type",
          file.endsWith(".gif")
            ? "image/gif"
            : file.endsWith(".png")
              ? "image/png"
              : "text/plain; charset=utf-8",
        );
        res.end(data);
      } catch {
        res.statusCode = 404;
        res.end();
      }
    });
  },
};

const server = await createServer({
  configFile: false,
  root: import.meta.dirname,
  cacheDir: join(tmpdir(), "trainyard-guide-preview"),
  plugins: [files, react(), tailwindcss()],
  resolve: {
    alias: [
      { find: "@gibhub", replacement: join(web, "src") },
      ...["react", "react-dom"].map((n) => ({
        find: new RegExp(`^${n}(/.*)?$`),
        replacement: join(web, "node_modules", n) + "$1",
      })),
      {
        find: /^tailwindcss$/,
        replacement: join(web, "node_modules/tailwindcss/index.css"),
      },
    ],
  },
  server: {
    host: "127.0.0.1",
    port,
    strictPort: true,
    fs: { allow: [guide, resolve(web, "..")] },
  },
});
await server.listen();
console.log(`http://127.0.0.1:${port}`);
