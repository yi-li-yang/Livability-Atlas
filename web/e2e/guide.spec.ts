import { expect, type Page, test } from "@playwright/test";
import { latLngToCell } from "h3-js";

// A first visit: this browser has not seen the guide (the other specs start as if it had).
test.use({ storageState: { cookies: [], origins: [] } });

const guide = (page: Page) => page.getByRole("dialog");
const button = (page: Page, name: string) =>
  guide(page).getByRole("button", { name, exact: true });
const howItWorks = (page: Page) =>
  page.getByRole("button", { name: "How it works" });

async function ready(page: Page) {
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
}

/** Whether the card is wholly inside the window. */
async function insideWindow(page: Page): Promise<boolean> {
  const box = await guide(page).boundingBox();
  const view = page.viewportSize();
  if (!box || !view) return false;
  return (
    box.x >= 0 &&
    box.y >= 0 &&
    box.x + box.width <= view.width &&
    box.y + box.height <= view.height
  );
}

test.describe("on a desktop", () => {
  test("a first visit shows the guide's first step, outlining the legend", async ({
    page,
  }) => {
    await page.goto("/");
    await ready(page);
    await expect(guide(page)).toBeVisible();
    await expect(guide(page)).toContainText("1 of 4");
    await expect(button(page, "Skip")).toBeVisible();
    await expect(button(page, "Next")).toBeVisible();
    await expect(button(page, "Back")).toHaveCount(0);
    await expect(guide(page)).toBeFocused();
    // The legend grows as the data comes in, and the outline follows it a frame later.
    await expect(async () => {
      const outline = await page.getByTestId("guide-outline").boundingBox();
      const legend = await page
        .getByRole("region", { name: "Legend" })
        .boundingBox();
      if (!outline || !legend) throw new Error("no outline or no legend");
      expect(outline.x).toBeLessThanOrEqual(legend.x);
      expect(outline.y).toBeLessThanOrEqual(legend.y);
      expect(outline.x + outline.width).toBeGreaterThanOrEqual(
        legend.x + legend.width,
      );
    }).toPass({ timeout: 10_000 });
  });

  test("Skip hides the guide, and a reload does not bring it back", async ({
    page,
  }) => {
    await page.goto("/");
    await ready(page);
    await button(page, "Skip").click();
    await expect(guide(page)).toHaveCount(0);
    await expect(page.getByTestId("guide-outline")).toHaveCount(0);
    await page.reload();
    await ready(page);
    await expect(howItWorks(page)).toBeVisible();
    await expect(guide(page)).toHaveCount(0);
  });

  test("How it works starts the guide again from its first step, and only once", async ({
    page,
  }) => {
    await page.goto("/");
    await ready(page);
    await button(page, "Skip").click();
    await howItWorks(page).click();
    await expect(guide(page)).toContainText("1 of 4");
    await button(page, "Next").click();
    await expect(guide(page)).toContainText("2 of 4");
    // Pressed while the guide shows, it starts again; it does not add a second card.
    await howItWorks(page).click();
    await expect(guide(page)).toHaveCount(1);
    await expect(guide(page)).toContainText("1 of 4");
  });

  test("Next walks the four steps, Back returns, and Done ends the guide for good", async ({
    page,
  }) => {
    await page.goto("/");
    await ready(page);
    const before = page.url();
    await button(page, "Next").click();
    await expect(guide(page)).toContainText("2 of 4");
    await expect(guide(page)).toBeFocused();
    await button(page, "Back").click();
    await expect(guide(page)).toContainText("1 of 4");
    for (const step of [2, 3, 4]) {
      await button(page, "Next").click();
      await expect(guide(page)).toContainText(`${step} of 4`);
    }
    await expect(button(page, "Next")).toHaveCount(0);
    await button(page, "Done").click();
    await expect(guide(page)).toHaveCount(0);
    // The guide changes nothing the user set.
    expect(page.url()).toBe(before);
    await page.reload();
    await ready(page);
    await expect(howItWorks(page)).toBeVisible();
    await expect(guide(page)).toHaveCount(0);
  });

  test("Esc skips the guide", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    await expect(guide(page)).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(guide(page)).toHaveCount(0);
    await page.reload();
    await ready(page);
    await expect(howItWorks(page)).toBeVisible();
    await expect(guide(page)).toHaveCount(0);
  });

  test("a link that carries a profile shows the guide, and the guide leaves the profile as it is", async ({
    page,
  }) => {
    await page.goto("/#v=2&w=transport:5");
    await ready(page);
    await expect(guide(page)).toContainText("1 of 4");
    for (let step = 0; step < 3; step++) await button(page, "Next").click();
    await button(page, "Done").click();
    await expect(
      page.getByRole("slider", { name: "Weight of Transport" }),
    ).toHaveValue("5");
    expect(page.url()).toContain("transport:5");
  });

  test("the card stays inside the window when the window gets smaller", async ({
    page,
  }) => {
    await page.goto("/");
    await ready(page);
    await expect(guide(page)).toBeVisible();
    for (let step = 1; step <= 4; step++) {
      await page.setViewportSize({ width: 1280, height: 800 });
      await expect.poll(() => insideWindow(page)).toBe(true);
      await page.setViewportSize({ width: 700, height: 500 });
      await expect.poll(() => insideWindow(page)).toBe(true);
      if (step < 4) await button(page, "Next").click();
    }
  });
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  const sheet = (page: Page) =>
    page.getByRole("complementary", { name: "Your preferences" });
  const handle = (page: Page) =>
    page.getByRole("button", { name: "What matters to you" });
  const reasons = (page: Page) =>
    page.getByRole("complementary", { name: "Why this score" });

  test("a link that opens a hex cell is not covered by the guide, which waits for the next visit", async ({
    page,
  }) => {
    const soho = latLngToCell(51.5136, -0.1337, 9);
    await page.goto(`/#v=2&cell=${soho}`);
    await ready(page);
    await expect(reasons(page)).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(guide(page)).toHaveCount(0);
    await expect.poll(() => page.url()).toContain(`cell=${soho}`);

    await page.goto("about:blank");
    await page.goto("/#v=2");
    await ready(page);
    await expect(guide(page)).toContainText("1 of 4");
  });

  test("step 2 closes a cell's reasons and opens the sheet, and step 4 shuts it", async ({
    page,
  }) => {
    await page.goto("/#v=2&s=all");
    await ready(page);
    await page.waitForLoadState("networkidle");
    await expect(guide(page)).toContainText("1 of 4");
    await expect.poll(() => insideWindow(page)).toBe(true);

    // A tap on London's centre, which the app puts halfway between the legend and the sheet's bar
    // (as in phone.spec.ts), opens a cell's reasons. The card, under the legend, is clear of it.
    const legend = await page
      .getByRole("region", { name: "Legend" })
      .boundingBox();
    const card = await guide(page).boundingBox();
    const bar = await sheet(page).boundingBox();
    const map = await page.getByTestId("map").boundingBox();
    if (!legend || !card || !bar || !map) throw new Error("no page");
    const x = map.x + map.width / 2;
    const y = (legend.y + legend.height + bar.y) / 2;
    expect(card.y + card.height).toBeLessThan(y);
    await expect(async () => {
      await page.touchscreen.tap(x, y);
      await expect(reasons(page)).toBeVisible({ timeout: 700 });
    }).toPass({ timeout: 15_000 });
    await expect(sheet(page)).toBeHidden();

    await button(page, "Next").tap();
    await expect(guide(page)).toContainText("2 of 4");
    await expect(reasons(page)).toHaveCount(0);
    await expect(handle(page)).toHaveAttribute("aria-expanded", "true");
    await expect(
      page.getByRole("slider", { name: "Weight of Transport" }),
    ).toBeVisible();
    // The card sits at the top, clear of the sheet.
    const open = await sheet(page).boundingBox();
    const top = await guide(page).boundingBox();
    if (!open || !top) throw new Error("the sheet or the card is not shown");
    expect(top.y + top.height).toBeLessThanOrEqual(open.y);

    await button(page, "Next").tap();
    await expect(guide(page)).toContainText("3 of 4");
    await expect(page.getByTestId("presets")).toBeInViewport();
    await button(page, "Next").tap();
    await expect(guide(page)).toContainText("4 of 4");
    await expect(handle(page)).toHaveAttribute("aria-expanded", "false");
    await button(page, "Done").tap();
    await expect(guide(page)).toHaveCount(0);
    await expect(handle(page)).toHaveAttribute("aria-expanded", "false");
  });
});
