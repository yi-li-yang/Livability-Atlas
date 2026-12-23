import { expect, type Page, test } from "@playwright/test";
import { clearOfPanel } from "./clip";

// The fixture bundle holds six invented sites around Soho (make_fixture.py), five of them within
// 500 m of this hex cell.
const SOHO = "89195da4987ffff";

async function open(page: Page, hash = "") {
  await page.goto(`/${hash}`);
  const map = page.getByTestId("map");
  await expect(map).toHaveAttribute("data-cells", /^[1-9]\d*$/);
  await expect(page.getByTestId("factor-tree")).toBeVisible();
  await page.waitForLoadState("networkidle");
  return map;
}

test("the switch draws what is going to be built, with a key of the stages", async ({
  page,
}) => {
  const map = await open(page);
  const box = page.getByRole("checkbox", { name: "What is going to be built" });
  await expect(box).not.toBeChecked();
  await expect(map).toHaveAttribute("data-sites", "0");
  const clip = await clearOfPanel(page, map);
  const before = await page.screenshot({ clip });

  await box.check();
  await expect(map).toHaveAttribute("data-sites", "6");
  const key = page.getByRole("list", { name: "What the marks mean" });
  await expect(key.getByRole("listitem")).toHaveText([
    "Being built",
    "Has permission",
    "Waiting for a decision",
  ]);
  await expect
    .poll(async () => (await page.screenshot({ clip })).equals(before))
    .toBe(false);

  // The key makes the legend taller, and the preferences make room for it.
  const bottomOf = async (name: string) => {
    const panel = await page.getByRole("complementary", { name }).boundingBox();
    return panel ? panel.y + panel.height : Number.NaN;
  };
  const legend = page.getByRole("region", { name: "Legend" });
  await expect
    .poll(async () => {
      const top = (await legend.boundingBox())?.y ?? Number.NaN;
      return top - (await bottomOf("Your preferences"));
    })
    .toBeGreaterThanOrEqual(0);

  await box.uncheck();
  await expect(map).toHaveAttribute("data-sites", "0");
  await expect(key).toHaveCount(0);
});

test("the reasons list the sites near a hex cell, nearest first, whether or not the map draws them", async ({
  page,
}) => {
  await open(page, `#cell=${SOHO}`);
  const near = page.getByRole("region", { name: "What is going to be built" });
  await expect(near).toBeVisible();
  const items = near.getByRole("listitem");
  await expect(items).toHaveCount(4);
  const metres = async () =>
    (await items.locator("span.tabular-nums").allTextContents()).map(Number);
  const shown = await metres();
  expect([...shown].sort((a, b) => a - b)).toEqual(shown);
  expect(Math.max(...shown)).toBeLessThanOrEqual(500);
  await expect(near).toContainText("340 of 900 homes still to be built");
  await expect(near).toContainText("Example planning reference EX/01/TEST");
  await expect(near).toContainText("23 December 2026");

  await near.getByRole("button", { name: "Show all 5 sites" }).click();
  await expect(items).toHaveCount(5);
  await expect(near).toContainText("45 homes asked for");
  await expect(near).not.toContainText("Example Dock"); // 1.3 km away
});

test("a bundle without the sites shows neither the switch nor the list", async ({
  page,
}) => {
  await page.route("**/manifest.json", async (route) => {
    const reply = await route.fetch();
    const { planned_sites: _, ...manifest } = await reply.json();
    await route.fulfill({ json: manifest });
  });
  await open(page, `#cell=${SOHO}`);
  await expect(
    page.getByRole("complementary", { name: "Why this score" }),
  ).toBeVisible();
  await expect(page.getByText("What is going to be built")).toHaveCount(0);
});
