import { expect, type Page, test } from "@playwright/test";

// The critique of the map (2026-11-23): the legend's keys look like the map draws the cells, it
// names the grey that hard limits leave, and its slider says what it does in plain words.

async function openApp(page: Page, path = "/") {
  await page.goto(path);
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await page.waitForLoadState("networkidle");
}

const legend = (page: Page) => page.getByRole("region", { name: "Legend" });

test("each key in the legend is a small hexagon, drawn as the map draws its cells", async ({
  page,
}) => {
  await openApp(page);
  const key = legend(page).getByTestId("few-homes-key");
  await expect(key).toBeVisible();
  expect(await key.evaluate((element) => element.tagName.toLowerCase())).toBe(
    "svg",
  );
  await expect(key.locator("polygon")).toHaveCount(1);
});

test("with a hard limit, the legend names the grey and counts the hex cells it leaves out", async ({
  page,
}) => {
  await openApp(page);
  await expect(legend(page)).not.toContainText("Left out by your hard limits");
  // A new page, so that the app reads the limit from the link as it opens.
  await page.goto("about:blank");
  await openApp(page, "/#l=station-proximity:max:0.1");
  await expect(legend(page)).toContainText(
    /Left out by your hard limits: [\d,]+ of [\d,]+/,
  );
  await expect(legend(page).getByTestId("left-out-key")).toBeVisible();
});

test("the preferences give way to the legend as it grows, and never lie under it", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  // Two limits: one that cells fail and one that cells have no data for, so both keys show.
  await openApp(page, "/#l=station-proximity:max:3,gp-walk:max:100");
  await expect(legend(page).getByTestId("left-out-key")).toBeVisible();
  await expect(legend(page).getByTestId("unchecked-key")).toBeVisible();
  const panel = await page
    .getByRole("complementary", { name: "Your preferences" })
    .boundingBox();
  const box = await legend(page).boundingBox();
  if (!panel || !box) throw new Error("a panel is not drawn");
  expect(panel.y + panel.height).toBeLessThanOrEqual(box.y);
  expect(panel.height).toBeGreaterThan(150);
});

test("the legend names the hex cells with homes but no value for the measure shown", async ({
  page,
}) => {
  await openApp(page);
  await expect(legend(page).getByTestId("no-data-key")).toHaveCount(0);
  await page.goto("about:blank");
  await openApp(page, "/#view=gp-walk");
  await expect(legend(page)).toContainText(/No data: [\d,]+ hex cells?/);
});

test("the page itself does not scroll: only the panels do", async ({
  page,
}) => {
  await openApp(page);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollHeight - window.innerHeight,
    ),
  ).toBeLessThanOrEqual(0);
});

test("the slider says it sets how strong the colours are", async ({ page }) => {
  await openApp(page);
  const slider = legend(page).getByRole("slider", { name: "Colour strength" });
  await expect(slider).toHaveValue("80");
  await expect(legend(page)).toContainText("Colour strength");
  await expect(legend(page)).not.toContainText("Cell opacity");
});
