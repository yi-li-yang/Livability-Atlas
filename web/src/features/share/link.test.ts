import { describe, expect, it } from "vitest";
import { decodeProfile } from "../../profile/storage";
import { decodeSeen, encodeSeen, linkText } from "./link";

const CELL = "89195da6dabffff";

describe("encodeSeen", () => {
  it("writes the open hex cell and what the map shows", () => {
    expect(encodeSeen({ cell: CELL, view: "noise" })).toBe(
      `cell=${CELL}&view=noise`,
    );
  });

  it("writes nothing for nothing open and the livability score on the map", () => {
    expect(encodeSeen({ cell: null, view: null })).toBe("");
    expect(encodeSeen({ cell: CELL, view: null })).toBe(`cell=${CELL}`);
  });
});

describe("decodeSeen", () => {
  it("reads the cell and the view from a fragment that also holds the profile", () => {
    expect(
      decodeSeen(`#v=2&w=safety:5&cell=${CELL}&view=walk-to-station`),
    ).toEqual({ cell: CELL, view: "walk-to-station" });
  });

  it("leaves out a cell that is not a hex cell id, and a view that is not an id", () => {
    expect(decodeSeen("#cell=8919&view=Noise!")).toEqual({
      cell: null,
      view: null,
    });
    expect(decodeSeen(`#cell=${CELL.toUpperCase()}`).cell).toBeNull();
    expect(decodeSeen("#cell=%3Cscript%3E").cell).toBeNull();
  });

  it("reads nothing from an empty fragment", () => {
    expect(decodeSeen("")).toEqual({ cell: null, view: null });
  });
});

describe("linkText", () => {
  it("puts the profile first and what is seen after it", () => {
    expect(linkText("v=2&w=safety:5", { cell: CELL, view: null })).toBe(
      `v=2&w=safety:5&cell=${CELL}`,
    );
    expect(linkText("", { cell: CELL, view: "noise" })).toBe(
      `cell=${CELL}&view=noise`,
    );
    expect(linkText("v=2&w=safety:5", { cell: null, view: null })).toBe(
      "v=2&w=safety:5",
    );
  });

  it("leaves the profile readable from a link that also holds what is seen", () => {
    const text = linkText("v=2&w=safety:5", { cell: CELL, view: "noise" });
    expect(decodeProfile(text).weights).toEqual({ safety: 5 });
  });
});
