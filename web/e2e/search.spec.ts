import { expect, test } from "@playwright/test";

// Search engines, share previews and AI agents read the page as text and run no JavaScript. These
// tests read the built page and files the way they do: as served, before any script runs.
const SITE = "https://yi-li-yang.github.io/Livability-Atlas/";

const served = async (
  request: import("@playwright/test").APIRequestContext,
  path: string,
) => {
  const response = await request.get(path);
  expect(response.status()).toBe(200);
  return response.text();
};

const attribute = (html: string, tag: RegExp, name: string) =>
  html.match(tag)?.[0].match(new RegExp(`${name}="([^"]*)"`))?.[1];

test("the built page names the site and says what it is for, without JavaScript", async ({
  request,
}) => {
  const html = await served(request, "/");

  expect(html).toContain(
    "<title>Livability Atlas: find the London area that fits your life</title>",
  );
  const description = attribute(
    html,
    /<meta\s+name="description"[^>]*>/,
    "content",
  );
  expect(description).toMatch(/London area/);
  expect(description?.length).toBeGreaterThanOrEqual(120);
  expect(description?.length).toBeLessThanOrEqual(160);
  expect(attribute(html, /<link\s+rel="canonical"[^>]*>/, "href")).toBe(SITE);
  expect(attribute(html, /<meta\s+property="og:image"[^>]*>/, "content")).toBe(
    `${SITE}preview.png`,
  );
  // The words inside #root, which the app replaces once it loads.
  expect(html).toMatch(/<div id="root">\s*<main[^>]*>\s*<h1>/);
  expect(html).toContain("What it measures");
});

test("the built page's structured data parses, and describes the app and its data", async ({
  request,
}) => {
  const html = await served(request, "/");
  const blocks = [
    ...html.matchAll(
      /<script type="application\/ld\+json">([\s\S]*?)<\/script>/g,
    ),
  ];
  expect(blocks).toHaveLength(1);
  const data = JSON.parse(blocks[0][1]);
  const types = data["@graph"].map(
    (node: { "@type": string }) => node["@type"],
  );
  expect(types).toEqual(expect.arrayContaining(["WebApplication", "Dataset"]));
  const app = data["@graph"].find(
    (node: { "@type": string }) => node["@type"] === "WebApplication",
  );
  expect(app.url).toBe(SITE);
  expect(app.isAccessibleForFree).toBe(true);
  expect(app.areaServed.name).toBe("Greater London");
});

test("the sitemap, the summary for agents and the preview image are served", async ({
  request,
}) => {
  expect(await served(request, "/sitemap.xml")).toContain(`<loc>${SITE}</loc>`);
  expect(await served(request, "/llms.txt")).toMatch(/^# Livability Atlas\n/);
  // Google Search Console's proof that the owner owns the site. Removing it ends their access.
  expect(await served(request, "/google56f3d4443af7bee7.html")).toBe(
    "google-site-verification: google56f3d4443af7bee7.html",
  );
  const image = await request.get("/preview.png");
  expect(image.status()).toBe(200);
  expect(image.headers()["content-type"]).toBe("image/png");
});

test("the app replaces the words for readers without JavaScript once it loads", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByTestId("map")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "What it measures" }),
  ).toHaveCount(0);
});
