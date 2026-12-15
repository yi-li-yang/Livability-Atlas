# "Copy link": share what you see

Status: approved by the owner on 2026-12-15, with the plan beside it (one of four ideas taken from a comparison with the UK Liveability Index).

## The problem

The link already carries the preference profile: the weights, the directions, the hard limits, the bands of full marks and the way the factors combine are written after the `#` of the address (`profile/storage.ts`), so a copied address shares them. Two things are missing. Nothing on the page says so, or copies the link; and the link forgets what the person was looking at: the hex cell whose reasons are open, and what the map shows ("Show on the map"). A friend who opens it sees the same scores, but not the area or the measure the sender meant.

## Goals, non-goals, anti-goals

- **Goal:** a "Copy link" button that copies a link to what is on the screen: the profile, the hex cell whose reasons are open, and what the map shows. Opening the link shows the same: the map goes to the hex cell and opens its reasons, and shows the same factor or measure.
- **Non-goal:** a short link or a link service. The link stays in the address, and nothing is sent anywhere (D08).
- **Anti-goal:** a link that says who sent it. It never carries the user's places or their choices (a faith, an ethnic group), as today; nor the layout of the factor tree or the map's colouring, which are how a person likes to see the app, not what they share.

## Approaches

| | What | Trade-off |
| --- | --- | --- |
| **A (chosen)** | Keep the hex cell and the view in the address all the time, as the profile already is, and copy the address | One rule: the address is always the link; the address bar can be copied too |
| B | Add them only when "Copy link" is pressed | The address bar would hold a link that differs from the button's |

## The design

- **The address:** after the profile's parts, `cell=<hex cell id>` while a cell's reasons are open, and `view=<factor or measure id>` while the map shows one in place of the livability score. With neither, the address is as today. A link without a profile but with a cell keeps the profile saved in the browser, as a link with no profile does today.
- **Opening a link:** once the data has loaded, a `cell` that the bundle has opens its reasons and moves the map to it, as choosing a top neighbourhood does; a `view` that the bundle offers is shown. Anything else is left out without an error: the text comes from outside, and a bad link must not break the app. The first-visit guide does not start on a visit whose link opens a hex cell, since it would cover the place (on a phone it would close it); it shows on the next visit.
- **The button:** "Copy link", in the header beside "How it works". It copies the page's address. Then a short message floats under it for a few seconds, read out by screen readers, so that it takes no room in the header on a phone: "Link copied. Your places and choices are not in it." Where the browser refuses, it says "Copy the address from the address bar." Its title says what the link holds: "A link to this map: your weights, what the map shows and the hex cell you have open. Your places and choices stay in this browser."

## What is left to the builder

Where the reading and writing of the two parts live (beside the profile's link text, or in their own small module), and the exact delay before "Link copied" goes.
