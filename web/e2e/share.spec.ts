import { expect, type Page, test } from "@playwright/test";
import { cellToLatLng, gridRingUnsafe, latLngToCell } from "h3-js";
import { clearCentre } from "./clip";

/** Opens the app at `path` and returns a pixel over the fixture's cells. */
async function openOverCells(page: Page, path = "/") {
  await page.goto(path);
  const map = page.getByTestId("map");
  await expect(map).toHaveAttribute("data-cells", /^[1-9]\d*$/);
  await page.waitForLoadState("networkidle");
  return clearCentre(page, map);
}

const reasons = (page: Page) =>
  page.getByRole("complementary", { name: "Why this score" });

test("opening a link with a hex cell moves the map there, close in", async ({
  page,
}) => {
  // A cell five rings from Soho, inside the fixture's cells but away from the first view.
  const cell = gridRingUnsafe(latLngToCell(51.5136, -0.1337, 9), 5)[0];
  await page.goto(`/#v=2&cell=${cell}`);
  await expect(reasons(page)).toBeVisible();
  const map = page.getByTestId("map");
  await expect(map).toHaveAttribute("data-zoom", "13.0", { timeout: 10_000 });
  const [lat, lng] = cellToLatLng(cell);
  await expect
    .poll(async () => {
      const [x, y] = ((await map.getAttribute("data-centre")) ?? "0,0")
        .split(",")
        .map(Number);
      return Math.max(Math.abs(x - lng), Math.abs(y - lat));
    })
    .toBeLessThan(0.003);
});

test("the link keeps the hex cell whose reasons are open, so that a friend opening it sees them too", async ({
  page,
  storageState,
}) => {
  const { x, y } = await openOverCells(page, "/#v=2&w=safety:5");
  await expect(async () => {
    await page.mouse.move(x, y);
    await page.mouse.click(x, y);
    await expect(reasons(page)).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await expect.poll(() => page.url()).toMatch(/&cell=8[0-9a-f]{14}$/);
  expect(page.url()).toContain("w=safety:5");
  const where = await reasons(page).locator("p").first().textContent();

  const friend = await page.context().browser()?.newContext({ storageState });
  if (!friend) throw new Error("no browser");
  const theirs = await friend.newPage();
  await theirs.goto(page.url());
  await expect(reasons(theirs)).toBeVisible();
  await expect(reasons(theirs).locator("p").first()).toHaveText(where ?? "");
  await friend.close();

  // Closing the reasons takes the cell out of the link.
  await page.keyboard.press("Escape");
  await expect.poll(() => page.url()).not.toContain("cell=");
});

test("the link keeps what the map shows", async ({ page }) => {
  await openOverCells(page);
  await page
    .getByRole("combobox", { name: "Show on the map" })
    .selectOption({ label: "Transport" });
  await expect.poll(() => page.url()).toContain("view=transport");
  // Back to the livability score, the link drops the view.
  await page
    .getByRole("combobox", { name: "Show on the map" })
    .selectOption({ label: "Livability score" });
  await expect.poll(() => page.url()).not.toContain("view=");
  await page
    .getByRole("combobox", { name: "Show on the map" })
    .selectOption({ label: "Transport" });

  await page.goto("about:blank");
  await openOverCells(page, "/#view=transport");
  await expect(
    page.getByRole("region", { name: "Legend" }).getByRole("heading"),
  ).toHaveText("Transport score");
});

test("Copy link puts the page's address on the clipboard and says so", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openOverCells(page, "/#v=2&w=safety:5");
  await page.getByRole("button", { name: "Copy link" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Link copied" }),
  ).toBeVisible();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toBe(page.url());
  expect(copied).toContain("w=safety:5");
});

test("where the browser will not copy, Copy link says to copy the address bar", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: () => Promise.reject(new Error("not allowed")) },
    });
  });
  await openOverCells(page);
  await page.getByRole("button", { name: "Copy link" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "address bar" }),
  ).toHaveText("Copy the address from the address bar.");
});

test("on a phone the message under Copy link keeps the header inside the screen", async ({
  browser,
  storageState,
}) => {
  const phone = await browser.newContext({
    storageState,
    viewport: { width: 375, height: 812 },
    hasTouch: true,
    permissions: ["clipboard-read", "clipboard-write"],
  });
  const page = await phone.newPage();
  await page.goto("/#v=2");
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await page.getByRole("button", { name: "Copy link" }).tap();
  await expect(
    page.getByRole("status").filter({ hasText: "Link copied" }),
  ).toBeVisible();
  const header = await page.locator("header").boundingBox();
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(wide).toBeLessThanOrEqual(375);
  expect(header?.width ?? 0).toBeLessThanOrEqual(375);
  const card = await page
    .getByRole("status")
    .filter({ hasText: "Link copied" })
    .boundingBox();
  expect(
    (card?.x ?? -1) >= 0 && (card?.x ?? 0) + (card?.width ?? 0) <= 375,
  ).toBe(true);
  await phone.close();
});

test("a link with a malformed or unknown hex cell opens the app with no reasons and no error", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await openOverCells(page, "/#cell=<script>&view=Not!An!Id");
  await expect(reasons(page)).toHaveCount(0);
  // A new fragment alone would not load the page again.
  await page.goto("about:blank");
  await openOverCells(page, "/#cell=8f2830828052d25");
  await expect(reasons(page)).toHaveCount(0);
  await expect(
    page.getByRole("region", { name: "Legend" }).getByRole("heading"),
  ).toHaveText("Livability score");
  expect(errors).toEqual([]);
});
