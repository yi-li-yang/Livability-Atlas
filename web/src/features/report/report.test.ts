import { describe, expect, it } from "vitest";
import { REPOSITORY, reportUrl } from "./report";

const CELL = "89194ad3207ffff";

describe("reportUrl", () => {
  it("opens the issue form, with the area, the version and the title filled in", () => {
    const url = new URL(
      reportUrl({
        cell: CELL,
        neighbourhood: { name: "Soho", area: "Westminster" },
        version: "01eb396a5f73",
      }),
    );
    expect(`${url.origin}${url.pathname}`).toBe(`${REPOSITORY}/issues/new`);
    expect(url.searchParams.get("template")).toBe("data-error.yml");
    expect(url.searchParams.get("area")).toBe(
      `Soho, Westminster (hex cell ${CELL})`,
    );
    expect(url.searchParams.get("version")).toBe("01eb396a5f73");
    expect(url.searchParams.get("title")).toBe(
      "A number looks wrong: Soho, Westminster",
    );
  });

  it("names the hex cell where no neighbourhood is named", () => {
    const url = new URL(
      reportUrl({ cell: CELL, neighbourhood: null, version: "v1" }),
    );
    expect(url.searchParams.get("area")).toBe(`hex cell ${CELL}`);
    expect(url.searchParams.get("title")).toBe(
      `A number looks wrong: hex cell ${CELL}`,
    );
  });

  it("leaves out a borough that the bundle does not name", () => {
    const url = new URL(
      reportUrl({
        cell: CELL,
        neighbourhood: { name: "Soho", area: "" },
        version: "v1",
      }),
    );
    expect(url.searchParams.get("area")).toBe(`Soho (hex cell ${CELL})`);
  });

  it("carries nothing but the form, the title, the area and the version (D08)", () => {
    const url = new URL(
      reportUrl({ cell: CELL, neighbourhood: null, version: "v1" }),
    );
    expect([...url.searchParams.keys()].sort()).toEqual([
      "area",
      "template",
      "title",
      "version",
    ]);
    expect(url.hash).toBe("");
  });
});
