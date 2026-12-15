import { expect, type Page, test } from "@playwright/test";
import { scoreToColour } from "../src/features/map/colour";
import { clearCentre } from "./clip";

/**
 * Opens the app (at `hash`, such as "#v=2&s=all" for every factor counted) and returns the pixel at
 * the middle of the map, which is over the fixture's cells.
 */
async function openOverCells(page: Page, hash = "") {
  await page.goto(`/${hash}`);
  const map = page.getByTestId("map");
  await expect(map).toHaveAttribute("data-cells", /^[1-9]\d*$/);
  await page.waitForLoadState("networkidle");
  const box = await map.boundingBox();
  if (!box) throw new Error("the map is not shown");
  return { ...(await clearCentre(page, map)), box };
}

test("hovering over a hex cell shows its score, rank, strengths and weakness", async ({
  page,
}) => {
  const { x, y } = await openOverCells(page);
  // The layer picks asynchronously: move until it has registered the cell.
  await expect(async () => {
    await page.mouse.move(x - 5, y - 5);
    await page.mouse.move(x, y);
    await expect(page.getByTestId("quick-look")).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  const card = page.getByTestId("quick-look");
  await expect(card).toContainText("out of 100");
  await expect(card.locator("p").first()).toContainText(/\w, \w/); // the neighbourhood and its borough
  await expect(card).toContainText(/Rank [\d,]+ of [\d,]+/);
  await expect(card).toContainText("Click for the reasons");
});

test("the quick look goes when the pointer leaves the map or the map moves, and does not come back", async ({
  page,
}) => {
  const { x, y } = await openOverCells(page);
  const card = page.getByTestId("quick-look");
  const hoverCell = async () =>
    expect(async () => {
      await page.mouse.move(x - 5, y - 5);
      await page.mouse.move(x, y);
      await expect(card).toBeVisible({ timeout: 500 });
    }).toPass({ timeout: 10_000 });

  // Onto the legend, which sits over the map: the card describes no cell any more.
  await hoverCell();
  const legend = page.getByRole("region", { name: "Legend" });
  const box = await legend.boundingBox();
  if (!box) throw new Error("no legend");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await expect(card).toBeHidden();

  // Off the page's map altogether, onto the heading.
  await hoverCell();
  await page.getByRole("heading", { name: "Livability Atlas" }).hover();
  await expect(card).toBeHidden();

  // Clicking the cell opens its reasons; closing them must not bring an old card back.
  await hoverCell();
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(async () => {
    await page.mouse.click(x, y);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await page.getByRole("heading", { name: "Livability Atlas" }).hover();
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(card).toBeHidden();
});

test("clicking a hex cell says why it scores what it does, and the parts add up", async ({
  page,
}) => {
  const { x, y } = await openOverCells(page);
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(async () => {
    await page.mouse.move(x, y);
    await page.mouse.click(x, y);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });

  // The factors that count, each with what it adds: at the start, the three that hold an essential
  // (D14).
  for (const name of ["Transport", "Environment", "Safety"]) {
    await expect(
      panel.locator("summary", { hasText: name }).first(),
    ).toBeVisible();
  }
  const heading = await panel
    .getByText(/out of 100/)
    .first()
    .textContent();
  const score = Number(heading?.match(/(\d+)\s*out of 100/)?.[1]);
  const contributions = (
    await panel
      .locator(":scope > ul > li > details > summary")
      .allTextContents()
  ).map((text) => Number(text.match(/(\d+) of \d+ points/)?.[1]));
  expect(contributions).toHaveLength(3);
  const total = contributions.reduce((a, b) => a + b, 0);
  // Each is rounded to a whole number, so they add up to the score within the rounding.
  expect(Math.abs(total - score)).toBeLessThanOrEqual(2);
  // The answer at the top, as in the quick look and the phone's peek: what helps and what hurts,
  // and that the points add up to the score.
  // The fixture's centre cell has both a strength and a weakness (a factor under 50).
  const short = panel.getByRole("list", { name: "In short" });
  const below = (
    await panel
      .locator(":scope > ul > li > details > summary")
      .allTextContents()
  ).some((text) => {
    const [, got, of] = text.match(/(\d+) of (\d+) points/) ?? [];
    return Number(got) < Number(of) / 2;
  });
  await expect(short).toContainText("+ ");
  if (below) await expect(short).toContainText("− ");
  await expect(
    panel.getByText(`The points from each factor add up to ${score}.`),
  ).toBeVisible();

  // Opening a factor shows what is inside it.
  await panel.locator("summary", { hasText: "Transport" }).first().click();
  await expect(panel.getByText("Getting around")).toBeVisible();
  await panel.locator("summary", { hasText: "Getting around" }).first().click();
  await expect(
    panel.getByText("Walk to the nearest station", { exact: true }),
  ).toBeVisible();
  // The service level starts at "Not counted" (D14), so it is not among the reasons.
  await expect(panel.getByText("Service level", { exact: true })).toHaveCount(
    0,
  );
});

test("the reasons end with a link to report a number that looks wrong, naming the hex cell and nothing of the profile", async ({
  page,
}) => {
  const { x, y } = await openOverCells(page, "#v=2&w=safety:5");
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(async () => {
    await page.mouse.move(x, y);
    await page.mouse.click(x, y);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  const link = panel.getByRole("link", {
    name: "Tell us on GitHub (opens in a new tab)",
  });
  await expect(link).toHaveAttribute("target", "_blank");
  const url = new URL((await link.getAttribute("href")) ?? "");
  expect(url.pathname).toBe("/yi-li-yang/Livability-Atlas/issues/new");
  // The form, the title, the area and the version, and nothing else: the title and the area name
  // the place the panel names, with no score (D08).
  expect([...url.searchParams.keys()].sort()).toEqual([
    "area",
    "template",
    "title",
    "version",
  ]);
  expect(url.searchParams.get("template")).toBe("data-error.yml");
  const where = (await panel.locator("p").first().textContent()) ?? "";
  expect(where).toMatch(/\w, \w/);
  expect(url.searchParams.get("title")).toBe(`A number looks wrong: ${where}`);
  const area = url.searchParams.get("area") ?? "";
  expect(area.startsWith(`${where} (hex cell `)).toBe(true);
  expect(area).toMatch(/\(hex cell 8[0-9a-f]{14}\)$/);
  expect(url.searchParams.get("version")).toMatch(/^[0-9a-f]{12}$/);
});

test("each bar in the reasons takes the colour of its own score: red for worse, blue-green for better", async ({
  page,
}) => {
  const { x, y } = await openOverCells(page);
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(async () => {
    await page.mouse.move(x, y);
    await page.mouse.click(x, y);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  // Open Safety and the Crime inside it, so that the bars of the measures inside are drawn too.
  await panel.getByText("Safety", { exact: true }).click();
  await panel.getByText("Crime", { exact: true }).click();
  await expect(panel.getByText("Burglary", { exact: true })).toBeVisible();

  const bars = panel.getByTestId("score-bar");
  expect(await bars.count()).toBeGreaterThan(4);
  for (const bar of await bars.all()) {
    const score = Number(await bar.getAttribute("data-score"));
    const [r, g, b] = scoreToColour(score);
    await expect(bar).toHaveCSS("background-color", `rgb(${r}, ${g}, ${b})`);
  }
  // A factor's own colour beside a score bar would read as a score (Safety's salmon by a green
  // bar), so the reasons draw no factor colours: the only colour in a row is its score's.
  await expect(panel.getByTestId("factor-swatch")).toHaveCount(0);
});

test("the reasons close with the button, with Escape, and by clicking where there is no cell", async ({
  page,
}) => {
  const { x, y, box } = await openOverCells(page);
  const panel = page.getByRole("complementary", { name: "Why this score" });
  const open = async () => {
    await expect(async () => {
      await page.mouse.move(x, y);
      await page.mouse.click(x, y);
      await expect(panel).toBeVisible({ timeout: 500 });
    }).toPass({ timeout: 10_000 });
  };

  await open();
  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);

  await open();
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);

  await open();
  await page.mouse.click(box.x + box.width - 30, box.y + 30);
  await expect(panel).toHaveCount(0);
});

test("the details of a measured indicator give its value, its curve, its kind of evidence and its source", async ({
  page,
}) => {
  // The service level starts at "Not counted" (D14), so this counts every factor.
  const { x, y } = await openOverCells(page, "#v=2&s=all");
  const panel = page.getByRole("complementary", { name: "Why this score" });
  await expect(async () => {
    await page.mouse.move(x, y);
    await page.mouse.click(x, y);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });

  const details = panel.getByTestId("evidence-service-level");
  await expect(details).toBeHidden(); // nothing of it shows until the factors are opened
  await panel.locator("summary", { hasText: "Transport" }).first().click();
  await panel.locator("summary", { hasText: "Getting around" }).first().click();
  await expect(details.getByText("Value here")).toBeHidden();
  await details.locator("summary").click();
  await expect(details.getByText(/^PTAL band /)).toBeVisible();
  await expect(details.getByText("How it scores")).toBeVisible();
  await expect(details.getByText(/Each value has its own score/)).toBeVisible();
  await expect(details.getByText("Measured directly")).toBeVisible();
  await expect(
    details.getByRole("link", { name: /PTAL/ }).first(),
  ).toHaveAttribute("href", /^https?:\/\//);
  await expect(details).toContainText("Transport for London");
  await expect(details).toContainText("Licence");
});
