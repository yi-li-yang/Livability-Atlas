import { expect, type Page, test } from "@playwright/test";

// The fixture bundle holds the known places near Soho: Bloomsbury, Covent Garden, Fitzrovia,
// Marylebone and Soho (make_fixture.py keeps the region file's places whose cells it has).
const PLACES = [
  "Bloomsbury",
  "Covent Garden",
  "Fitzrovia",
  "Marylebone",
  "Soho",
];

async function open(page: Page, hash = "") {
  await page.goto(`/${hash}`);
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await expect(page.getByTestId("factor-tree")).toBeVisible();
  await page.waitForLoadState("networkidle");
  const list = page.getByTestId("known-places");
  await expect(list.locator("summary")).toHaveText("Places you may know");
  await expect(list.getByRole("listitem")).toHaveCount(0); // shut at first
  await list.locator("summary").click();
  return list;
}

test("places you may know open from a link, each with a score and a rank, best first", async ({
  page,
}) => {
  const list = await open(page);
  const names = await list.getByRole("button").allTextContents();
  expect([...names].sort()).toEqual(PLACES);
  const scored = list.getByRole("listitem").filter({ hasText: /#\d/ });
  expect(await scored.count()).toBeGreaterThan(0);
  const scores = (
    await scored.locator("span.tabular-nums").allTextContents()
  ).map(Number);
  expect(scores.every((s) => s >= 0 && s <= 100)).toBe(true);
  expect([...scores].sort((a, b) => b - a)).toEqual(scores);
  const ranks = (await scored.locator(".text-muted").allTextContents()).map(
    (r) => Number(r.replace(/\D/g, "")),
  );
  expect([...ranks].sort((a, b) => a - b)).toEqual(ranks);
  await expect(list).toContainText(/rank among [\d,]+ hex cells/);
});

test("the places follow the user's weights", async ({ page }) => {
  const list = await open(page);
  const before = await list.getByRole("list").textContent();
  await page.getByRole("slider", { name: "Weight of Safety" }).fill("0");
  await page.getByRole("slider", { name: "Weight of Transport" }).fill("5");
  await expect(list.getByRole("list")).not.toHaveText(before ?? "");
});

test("choosing a place opens its reasons", async ({ page }) => {
  const list = await open(page);
  await list.getByRole("button", { name: "Soho" }).click();
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText("Soho");
});
