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
  await add(page, "Fitzrovia");
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (2)",
  );
  const table = shortlist(page).getByRole("table");
  await expect(table.getByRole("columnheader")).toHaveText([
    /Soho/,
    /Fitzrovia/,
  ]);
  const row = (name: string) =>
    table.getByRole("row").filter({
      has: page.getByRole("rowheader", { name, exact: true }),
    });
  await expect(row("Livability score").getByRole("cell")).toHaveText([
    /^\d{1,3}$/,
    /^\d{1,3}$/,
  ]);
  await expect(row("Rank").getByRole("cell")).toHaveText([
    /^#[\d,]+$/,
    /^#[\d,]+$/,
  ]);
  // At the start the essentials count: their rows follow.
  for (const factor of ["Transport", "Environment", "Safety"]) {
    await expect(row(factor).getByRole("cell")).toHaveText([
      /^(\d{1,3}|–)$/,
      /^(\d{1,3}|–)$/,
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
  await openPlace(page, "Covent Garden");
  const full = reasons(page).getByRole("button", {
    name: "Shortlist full: remove a place first",
  });
  await expect(full).toBeDisabled();

  await page.keyboard.press("Escape");
  const first = shortlist(page)
    .getByRole("button", { name: /^Remove / })
    .first();
  await first.click();
  await expect(shortlist(page).locator("summary")).toHaveText(
    "Your shortlist (3)",
  );
  await openPlace(page, "Covent Garden");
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
    .getByRole("columnheader")
    .getByRole("button")
    .first()
    .click();
  await expect(reasons(page)).toBeVisible();
  await expect(
    reasons(page).getByRole("button", { name: "Remove from shortlist" }),
  ).toBeVisible();
});
