// Runs the scene page in headless Chromium, drawn by the processor, for gen.py: a JSON
// request a line on stdin ({start: ...} or {draw: ..., out: file}), an answer a line on
// stdout. It serves the built page and the model itself, on this machine alone.
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { extname, join, normalize } from "node:path";
import { createInterface } from "node:readline";

const [web, page, model, chromium] = process.argv.slice(2);
const { chromium: browserType } = createRequire(join(web, "package.json"))(
  "playwright",
);
const TYPES = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".jpg": "image/jpeg",
};

const server = createServer(async (req, res) => {
  const path = normalize(new URL(req.url, "http://x").pathname);
  const file = path.startsWith("/model/")
    ? join(model, path.slice(7))
    : join(page, path);
  try {
    const data = await readFile(file);
    res.writeHead(200, {
      "Content-Type": TYPES[extname(file)] ?? "application/octet-stream",
    });
    res.end(data);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));

const browser = await browserType.launch({
  executablePath: chromium,
  args: [
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
  ],
});
const tab = await browser.newPage({
  viewport: { width: 1000, height: 700 },
  deviceScaleFactor: 2,
});
const say = (x) => process.stdout.write(JSON.stringify(x) + "\n");
tab.on("pageerror", (e) => console.error(String(e)));
tab.on("console", (m) => m.type() === "error" && console.error(m.text()));
await tab.goto(`http://127.0.0.1:${server.address().port}/index.html`);
say({ renderer: await tab.evaluate(() => window.guide.load()) });

for await (const line of createInterface({ input: process.stdin })) {
  const req = JSON.parse(line);
  if (req.start) {
    await tab.evaluate((s) => window.guide.start(s), req.start);
    // The canvas takes its new size on the next frame.
    await tab.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    // Fitted again, now that the camera has the picture's shape.
    await tab.evaluate((s) => window.guide.start(s), req.start);
    say({});
  } else {
    const { url, pins } = await tab.evaluate(
      (f) => window.guide.draw(f),
      req.draw,
    );
    await writeFile(
      req.out,
      Buffer.from(url.slice(url.indexOf(",") + 1), "base64"),
    );
    say({ pins });
  }
}
await browser.close();
server.close();
