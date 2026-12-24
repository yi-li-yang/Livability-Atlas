import { expect, type Page, test } from "@playwright/test";

// The fixture bundle names the same five invented primary schools for every hex cell
// (make_fixture.py). Education counts only once the user counts it.
const SOHO = "89195da4987ffff";
const LIST = "Nearest state primary schools";

async function open(page: Page, hash: string) {
  await page.goto(`/#${hash}&cell=${SOHO}`);
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await page.waitForLoadState("networkidle");
  return page.getByRole("complementary", { name: "Why this score" });
}

async function openPrimary(page: Page) {
  const reasons = page.getByRole("complementary", { name: "Why this score" });
  await reasons.getByText("Education", { exact: true }).click();
  await reasons.getByText("Primary school", { exact: true }).click();
  return reasons.getByRole("region", { name: LIST });
}

test("the primary school factor names the nearest schools, with their results", async ({
  page,
}) => {
  await open(page, "v=2&w=education:5");
  await expect(page.getByRole("heading", { name: LIST })).toBeHidden();
  const list = await openPrimary(page);
  const items = list.getByRole("listitem");
  await expect(items).toHaveCount(3);
  await expect(items.nth(0)).toContainText("4 min walk");
  await expect(items.nth(0)).toContainText(
    "71% of pupils reached the expected standard in reading, writing and maths at 11, 2023/24 to 2025/26 (78% in 2025/26)",
  );
  await expect(items.nth(1)).toContainText(
    "No result: its pupils leave at 7, before the tests at 11",
  );
  await expect(items.nth(2)).toContainText("Ages 3 to 11, Church of England");
  await expect(list).toContainText("Near does not mean a place");
  await expect(
    items.nth(0).getByRole("link", { name: "Example Primary School" }),
  ).toHaveAttribute(
    "href",
    "https://find-compare-schools-colleges.service.gov.uk/school/1",
  );

  await expect(list).not.toContainText("It can be much longer");
  await list.getByRole("button", { name: "Show all 5" }).click();
  await expect(items).toHaveCount(5);
  await expect(items.nth(3)).toContainText(
    "No final result for 2023/24 to 2025/26. In its present form since September 2024",
  );
  // The walk to the last one is an estimate, and only a list that shows it says so.
  await expect(items.nth(4)).toContainText("about 15 min walk");
  await expect(items.nth(4)).toContainText(
    "2023/24 and 2025/26 (50% in 2025/26)",
  );
  await expect(items.nth(4)).toContainText(
    "Proposed to close on 31 December 2026",
  );
  await expect(list).toContainText("It can be much longer");
});

test("nobody who does not count education meets the schools, or loads them", async ({
  page,
}) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  const reasons = await open(page, "v=2&w=safety:5");
  await expect(reasons).toBeVisible();
  await expect(page.getByRole("heading", { name: LIST })).toHaveCount(0);
  expect(asked.filter((url) => url.includes("schools.parquet"))).toEqual([]);
});

test("a bundle without the schools shows the factor and no list", async ({
  page,
}) => {
  await page.route("**/manifest.json", async (route) => {
    const reply = await route.fetch();
    const { schools: _, ...manifest } = await reply.json();
    await route.fulfill({ json: manifest });
  });
  const reasons = await open(page, "v=2&w=education:5");
  await reasons.getByText("Education", { exact: true }).click();
  await reasons.getByText("Primary school", { exact: true }).click();
  await expect(reasons).toContainText("Primary school results");
  await expect(page.getByRole("heading", { name: LIST })).toHaveCount(0);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("the schools fit the sheet's width", async ({ page }) => {
    const reasons = await open(page, "v=2&w=education:5");
    await reasons.getByRole("button", { name: "Show the reasons" }).click();
    const list = await openPrimary(page);
    await expect(list.getByRole("listitem")).toHaveCount(3);
    const wide = await reasons.evaluate((e) => e.scrollWidth > e.clientWidth);
    expect(wide).toBe(false);
  });
});
