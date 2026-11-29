// Captures public/preview.png, the 1200 × 630 image that a share preview (Open Graph, Twitter)
// shows. It takes the same view and steps as the README image in preview.json, at the size a share
// preview needs. Run the app on London's full bundle first, then run this from web/:
//
//   npx vite --port 5181 --strictPort        (with ATLAS_DATA_DIR set if data/ is elsewhere)
//   node scripts/capture-share-preview.mjs
import { join } from "node:path";
import { chromium } from "@playwright/test";

const url =
  "http://localhost:5181/#v=2&w=transport:5,environment:5,safety:4,housing-and-cost:1,culture-and-leisure:4";
// On Windows the GPU draws WebGL through Direct3D 11 (playwright.config.ts says why).
const args =
  process.platform === "win32"
    ? ["--use-angle=d3d11", "--enable-unsafe-swiftshader"]
    : ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"];
const browser = await chromium.launch({ args });
try {
  const page = await browser.newPage({
    viewport: { width: 1200, height: 630 },
    colorScheme: "dark",
  });
  await page.goto(url);
  await page.waitForFunction(
    () =>
      Number(document.querySelector("[data-testid=map]")?.dataset.cells) > 0,
    undefined,
    { timeout: 120_000 },
  );
  await page.waitForSelector('aside[aria-label="Your preferences"]');
  await page.waitForFunction(() => document.fonts.status === "loaded");
  await page.mouse.move(8, 8);
  await page.waitForTimeout(4000);
  await page.evaluate(
    () =>
      new Promise((done) =>
        requestAnimationFrame(() => requestAnimationFrame(done)),
      ),
  );
  await page.waitForTimeout(300);
  await page.screenshot({
    path: join(import.meta.dirname, "../public/preview.png"),
  });
} finally {
  await browser.close();
}
