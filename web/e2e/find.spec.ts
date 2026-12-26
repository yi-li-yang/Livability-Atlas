import { expect, type Page, test } from "@playwright/test";

/** Opens the app on the fixture bundle, which holds the middle of London. */
async function open(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await page.waitForLoadState("networkidle");
  return page.getByRole("combobox", { name: "Find a postcode or a place" });
}

const options = (page: Page) => page.getByRole("search").getByRole("option");
const reasons = (page: Page) =>
  page.getByRole("complementary", { name: "Why this score" });
/** Where the map came to rest. */
const centre = async (page: Page) =>
  ((await page.getByTestId("map").getAttribute("data-centre")) ?? "")
    .split(",")
    .map(Number);

test("a place is found as it is typed, and Enter opens its reasons", async ({
  page,
}) => {
  const field = await open(page);
  await field.fill("kings cross");
  await expect(options(page)).toHaveText([
    "King's Cross & Bloomsbury NorthCamden",
  ]);
  await field.press("Enter");
  await expect(options(page)).toHaveCount(0);
  await expect(reasons(page)).toContainText("King's Cross & Bloomsbury North");
  await expect(field).toHaveValue("King's Cross & Bloomsbury North");
});

test("the arrows and a click choose among several matches", async ({
  page,
}) => {
  const field = await open(page);
  await field.fill("soho");
  await expect(options(page)).toHaveText([
    "SohoWestminster",
    "Fitzrovia West & SohoWestminster",
  ]);
  await field.press("ArrowDown");
  await expect(options(page).nth(1)).toHaveAttribute("aria-selected", "true");
  await field.press("Escape");
  await expect(options(page)).toHaveCount(0);
  await field.press("ArrowDown");
  await options(page).nth(0).click();
  await expect(field).toHaveValue("Soho");
  await expect(reasons(page)).toBeVisible();
});

test("a postcode moves the map to it, and is sent nowhere", async ({
  page,
}) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  const field = await open(page);
  expect(asked.some((url) => url.includes("postcodes.parquet"))).toBe(false);
  await field.fill("w1d3qf");
  await expect(options(page)).toHaveText([/^W1D 3QF/]);
  await field.press("Enter");
  await expect(reasons(page)).toBeVisible();
  await expect
    .poll(async () => Math.abs((await centre(page))[1] - 51.5133) < 0.01)
    .toBe(true);
  expect(page.url().toUpperCase()).not.toContain("W1D");
  expect(asked.some((url) => /w1d/i.test(url))).toBe(false);
});

test("the first part of a postcode moves the map and opens no hex cell", async ({
  page,
}) => {
  const field = await open(page);
  await field.fill("W1D");
  await expect(options(page)).toHaveText(["W1DPostcode district"]);
  await options(page).first().click();
  await expect(field).toHaveValue("W1D");
  await expect(reasons(page)).toHaveCount(0);
});

test("what is not there says so", async ({ page }) => {
  const field = await open(page);
  const status = page.getByRole("search").getByRole("status");
  await field.fill("ZZ9 9ZZ");
  await expect(status).toHaveText("That postcode is not in London.");
  await field.fill("Atlantis");
  await expect(status).toContainText("Nothing in London matches “Atlantis”.");
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("the field is in view at the start, and choosing shows the place on the map", async ({
    page,
  }) => {
    const field = await open(page);
    await expect(field).toBeInViewport();
    await field.fill("mayfair");
    await options(page).first().tap();
    await expect(reasons(page)).toContainText("Mayfair");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
});
