import { expect, type Page, test } from "@playwright/test";

async function open(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("map")).toHaveAttribute(
    "data-cells",
    /^[1-9]\d*$/,
  );
  await expect(page.getByTestId("factor-tree")).toBeVisible();
  await page.waitForLoadState("networkidle");
}

const reasons = (page: Page) =>
  page.getByRole("complementary", { name: "Why this score" });
const shortlist = (page: Page) => page.getByTestId("shortlist");

/** Opens a known place's reasons, from "Places you may know". */
async function openPlace(page: Page, name: string) {
  const known = page.getByTestId("known-places");
  if (!(await known.evaluate((d) => (d as HTMLDetailsElement).open))) {
    await known.locator("summary").click();
  }
  await known.getByRole("button", { name, exact: true }).click();
  await expect(reasons(page)).toBeVisible();
}

async function add(page: Page, name: string) {
  await openPlace(page, name);
  await reasons(page).getByRole("button", { name: "Add to shortlist" }).click();
  await expect(
    reasons(page).getByRole("button", { name: "Remove from shortlist" }),
  ).toBeVisible();
}

test("places added from their reasons are compared side by side: score, rank and each factor", async ({
  page,
}) => {
  await open(page);
  await expect(shortlist(page)).toHaveCount(0); // nothing until a place is added
  await add(page, "Soho");
  const said = (await reasons(page).textContent()) ?? "";
  const sohoScore = (said.match(/(\d{1,3}) out of 100/) ?? [])[1];
  expect(sohoScore).toBeTruthy();
  await add(page, "Bloomsbury");
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (2)",
  );
  const table = shortlist(page).getByRole("table");
  // Each column is named by its neighbourhood: Soho is in "Fitzrovia West & Soho".
  await expect(table.getByRole("columnheader")).toHaveText([
    /Soho/,
    /Bloomsbury/,
  ]);
  const row = (name: string) =>
    table.getByRole("row").filter({
      has: page.getByRole("rowheader", { name, exact: true }),
    });
  await expect(row("Livability score").getByRole("cell")).toHaveText([
    /^\d{1,3}( \(best\))?$/,
    /^\d{1,3}( \(best\))?$/,
  ]);
  await expect(row("Rank").getByRole("cell")).toHaveText([
    /^[\d,]+( \(best\))?$/,
    /^[\d,]+( \(best\))?$/,
  ]);
  // The table's score is the one the reasons gave.
  await expect(row("Livability score").getByRole("cell").first()).toHaveText(
    new RegExp(`^${sohoScore}( \\(best\\))?$`),
  );
  // At the start the essentials count: their rows follow.
  for (const factor of ["Transport", "Environment", "Safety"]) {
    await expect(row(factor).getByRole("cell")).toHaveText([
      /^(\d{1,3}|–)( \(best\))?$/,
      /^(\d{1,3}|–)( \(best\))?$/,
    ]);
  }
  // A weight that moves changes the scores.
  const before = await row("Livability score").textContent();
  await page.keyboard.press("Escape");
  await page.getByRole("slider", { name: "Weight of Transport" }).fill("5");
  await page.getByRole("slider", { name: "Weight of Safety" }).fill("0");
  await expect(row("Livability score")).not.toHaveText(before ?? "");
});

test("the shortlist stays in this browser across a reload, and never goes in the link", async ({
  page,
}) => {
  await open(page);
  await add(page, "Soho");
  const soho = (page.url().match(/cell=([0-9a-f]{15})/) ?? [])[1];
  expect(soho).toBeTruthy();
  await page.keyboard.press("Escape");
  await expect.poll(() => page.url()).not.toContain("cell=");
  await page.reload();
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (1)",
  );
  expect(page.url()).not.toContain(soho);
});

test("Remove takes a place off, and a fifth place cannot be added", async ({
  page,
}) => {
  await open(page);
  for (const name of ["Soho", "Fitzrovia", "Bloomsbury", "Marylebone"]) {
    await add(page, name);
  }
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (4)",
  );
  // Soho and Fitzrovia are both in "Fitzrovia West & Soho": the number tells them apart.
  const removes = await shortlist(page)
    .getByRole("button", { name: /^Remove / })
    .allTextContents();
  expect(new Set(removes).size).toBe(4);
  // A fifth place: the first top neighbourhood whose best cell is not on the shortlist already.
  const top = page.getByTestId("top-neighbourhoods");
  await top.locator("summary").click();
  const full = reasons(page).getByRole("button", {
    name: "Shortlist full: remove a place first",
  });
  const choices = top.getByRole("button");
  for (let i = 0; i < (await choices.count()); i++) {
    await choices.nth(i).click();
    await expect(reasons(page)).toBeVisible();
    if (await full.count()) break;
  }
  await expect(full).toBeDisabled();
  const fifth = page.url();

  await page.keyboard.press("Escape");
  const first = shortlist(page)
    .getByRole("button", { name: /^Remove / })
    .first();
  await first.click();
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (3)",
  );
  await page.goto("about:blank");
  await page.goto(fifth); // the link opens the fifth place's reasons again
  await reasons(page).getByRole("button", { name: "Add to shortlist" }).click();
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (4)",
  );
});

test("choosing a shortlisted place's name opens its reasons", async ({
  page,
}) => {
  await open(page);
  await add(page, "Marylebone");
  await page.keyboard.press("Escape");
  await expect(reasons(page)).toHaveCount(0);
  await shortlist(page)
    .getByRole("listitem")
    .first()
    .getByRole("button")
    .first()
    .click();
  await expect(reasons(page)).toBeVisible();
  await expect(
    reasons(page).getByRole("button", { name: "Remove from shortlist" }),
  ).toBeVisible();
});

test("the table's score is the livability score, whatever the map shows", async ({
  page,
}) => {
  await open(page);
  await page
    .getByRole("combobox", { name: "Show on the map" })
    .selectOption({ label: "Transport" });
  await add(page, "Soho");
  await add(page, "Bloomsbury");
  const big = reasons(page).locator('span[class*="text-[25px]"]');
  const bloomsbury = ((await big.textContent()) ?? "").trim();
  expect(bloomsbury).toMatch(/^\d{1,3}$/);
  const row = shortlist(page)
    .getByRole("table")
    .getByRole("row")
    .filter({ has: page.getByRole("rowheader", { name: "Livability score" }) });
  await expect(row.getByRole("cell").nth(1)).toHaveText(
    new RegExp(`^${bloomsbury}( \\(best\\))?$`),
  );
});

test("a stored hex cell that the map data does not have leaves the shortlist, so it never fills a place", async ({
  page,
}) => {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("seeded")) {
      sessionStorage.setItem("seeded", "1");
      localStorage.setItem(
        "atlas.shortlist.v1",
        JSON.stringify([
          "89195d00000ffff",
          "89195d00001ffff",
          "89195d00002ffff",
          "89195d00003ffff",
        ]),
      );
    }
  });
  await open(page);
  await expect(shortlist(page)).toHaveCount(0);
  await add(page, "Soho");
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (1)",
  );
  const kept = await page.evaluate(() =>
    JSON.parse(localStorage.getItem("atlas.shortlist.v1") ?? "[]"),
  );
  expect(kept).toHaveLength(1);
});
