import { expect, type Page, test } from "@playwright/test";

// The fixture bundle holds the known places near Soho (make_fixture.py keeps the region file's
// places whose cells it has).
const PLACES = ["Bloomsbury", "Fitzrovia", "Marylebone", "Soho"];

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
  ).map((text) => Number(text.replace(/\D/g, "")));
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

test("a place's score is its livability score, whatever the map shows", async ({
  page,
}) => {
  const list = await open(page);
  await page
    .getByRole("combobox", { name: "Show on the map" })
    .selectOption({ label: "Transport" });
  const soho = list.getByRole("listitem").filter({ hasText: "Soho" });
  const score = await soho.locator("span.tabular-nums").textContent();
  const rank = await soho.locator(".text-muted").first().textContent();
  await soho.getByRole("button").click();
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(panel).toContainText(
    `${(score ?? "").replace(/\D/g, "")} out of 100`,
  );
  const place = Number((rank ?? "").replace(/\D/g, ""));
  await expect(panel).toContainText(`rank ${place.toLocaleString("en-GB")} of`);
});

test("a place that fails a hard limit says it is left out, and why", async ({
  page,
}) => {
  const list = await open(page, "#l=station-proximity:max:0.1");
  const left = list.getByRole("listitem").filter({ hasText: "Left out" });
  expect(await left.count()).toBeGreaterThan(0);
  await expect(list).toContainText(
    "Left out: it fails one of your hard limits, so it is not ranked.",
  );
});
