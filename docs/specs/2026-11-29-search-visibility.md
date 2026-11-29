# Search visibility: make the live site findable

Status: built and live (#141), verified in Search Console and indexed by Google. The next search run, once the search tools catch up, is open.

## The problem

The live site, <https://yi-li-yang.github.io/Livability-Atlas/>, is a single-page app. Its `index.html` held only the title "Livability Atlas" and an empty `#root`; everything else is drawn by JavaScript. Search engines index little of such a page, and AI agents, which read pages as text and run no JavaScript, see two words. The baseline below shows it: the site came up in none of 11 searches, not even its own name.

## What changes

The framing is the one the owner chose: **find the London area that fits your life**, meaning how you live, your stage of life and what you put first.

- `web/index.html`:
  - Title: "Livability Atlas: find the London area that fits your life".
  - Description (150 characters): "Find the London area that fits how you live: your stage of life, your routine and what matters most, from rent and schools to green space and commute."
  - A canonical link to the live address.
  - Open Graph and Twitter card tags, with `preview.png` (1200 × 630). The tags give the address in full, because a share preview needs an absolute link.
  - JSON-LD: a `WebApplication` (free, in the browser, area served: Greater London), a `Dataset` (the London bundle, its licences, its creator and its coverage) and the `Person` who made both.
  - A short text inside `#root`: a heading, two paragraphs and a list of what the map measures. React replaces it when the app starts, so a crawler or a reader without JavaScript sees words, and a user sees them only for the moment before the app loads. A small inline style gives it the visual system's ground and ink in both themes, since the app's CSS comes with its script.
- `web/public/sitemap.xml`, with the one address.
- `web/public/llms.txt`, a plain-text summary for AI agents: what the map does, who it is for, what it measures, the data and licences, its limits and the links.
- `web/public/preview.png`, captured from the local app on London's full bundle with the same view and steps as the README's preview (`preview.json`), at 1200 × 630, in the dark theme. `web/scripts/capture-share-preview.mjs` captures it again.
- No `robots.txt`: a project page cannot serve one (it must be at the root of the domain), so the sitemap goes to Search Console instead.
- Air quality is left out of the words, because the public build may drop NO₂ and PM2.5 (plan A1).

## How it is checked

- `web/e2e/search.spec.ts` reads the built page as served, before any script runs: the title, the description (120 to 160 characters), the canonical link, the share image, the words inside `#root`, and the JSON-LD, which must parse and hold a `WebApplication` and a `Dataset`. It also checks that the sitemap, `llms.txt` and the image are served, and that the app replaces the words once it loads. The two tests of the page fail on the old `index.html`.
- The agentic search test below, run before the change, after the deploy, and again once Search Console shows the page indexed.

## The agentic search test

Two subagents, each with no knowledge of this repository in its brief.

1. **Search.** A subagent with web search answers each question as an AI assistant would (one or two searches each, the question as the first query) and records the first 10 results, which tools it would recommend, and why. Whether the site is found, and where, is read from its results.
2. **Text-only fetch.** A subagent fetches the live address as text, with no JavaScript, and says what the site is and who it is for, from that text only. It also asks for `llms.txt` and `sitemap.xml`.

### The questions

1. Which London area suits a young family on a budget?
2. London neighbourhood finder by lifestyle
3. Map of London areas scored by what matters to me
4. Where should I live in London?
5. Interactive map to find the best place to live in London for me
6. Tool to compare London neighbourhoods by rent, schools and green space
7. Which London area is best for a retired couple who want quiet streets and parks?
8. Where to live in London as a student with low rent and a short commute
9. London livability map from open data
10. Free tool that scores every London area by my own priorities
11. Livability Atlas London (the site's own name, as a control)

### Baseline: 2026-11-29, before the change

**Text-only fetch.** HTTP 200, and 23 characters of text: "Livability Atlas". The subagent could not say what the site is, who it is for or what it measures. `llms.txt` and `sitemap.xml`: 404.

**Search.** The site was not in the first 10 results of any question, nor for the quoted query `"Livability Atlas" open-source London hex map`.

| # | Site found | The top 3 results | Tools the subagent recommended |
| --- | --- | --- | --- |
| 1 | no | Foxtons family area guide (2018); Mumsnet thread; Ellis & Co blog | none: all articles and forum threads |
| 2 | no | london-borough.vercel.app/lifestyle (owner unknown); Good Migrations (two pages) | london-borough.vercel.app, SpareRoom's Where to Live Wizard, Good Migrations' Neighborhood Explorer, the GLA's MyLondon |
| 3 | no | a GLA deprivation briefing (2008); the GLA's MyLondon dataset page; a CBI report | MyLondon, the only one that scores areas by the factors you rank |
| 4 | no | Time Out's best places to live; WorldRemit blog; Barratt Homes guide | none: all lists of areas |
| 5 | no | a news story on Attic Self Storage's ranking; Randstad's borough map; a London Datastore page | MyLondon; Randstad (a fixed borough ranking); Barratt's price map by Tube stop |
| 6 | no | CBRE London Living (borough level); a London Datastore page; london-borough.vercel.app/compare | CBRE London Living, london-borough.vercel.app/compare, MyLondon |
| 7 | no | Expat Exchange retirees' guide (three URLs) | none |
| 8 | no | Foxtons student guide (2017); LSHTM area guide; GoStudyIn guide | none |
| 9 | no | a 2025 UCL paper on 15-minute neighbourhoods (two renders); the GLA's City-Wellness Atlas | Whereabouts London, UCL's healthy streets map, City-Wellness Atlas: none set by your own priorities |
| 10 | no | MyLondon dataset; a 2014 TNW story on a home-finding tool; MyLondon page | MyLondon, "the only free, official result that comes close" |
| 11 | no | the UCL paper (two renders); an Emergent Mind topic page | none: "found no resource with that name" |

What the baseline says about the field: the questions in the site's own framing (2, 3, 5, 6, 10) do find interactive tools, mostly the GLA's MyLondon and an unknown site, london-borough.vercel.app. Questions about a stage of life (1, 7, 8) and the plain "where should I live" (4) find only articles. So the words to win are "score", "my own priorities", "lifestyle", "compare" and "map", which the new title, description and text use.

### After the deploy: 2026-11-29, about an hour after the merge (#141)

**Text-only fetch.** HTTP 200, and about 1,400 characters of text: the new title, the heading, both paragraphs and the list of what the map measures. The subagent said, from that text alone, that the site is "a map-based tool for choosing a London area to live in", for "people choosing where to live in London, e.g. families with children, renters who work in the centre, retired people and students", and listed what it measures. `llms.txt` (200, `text/plain`) and `sitemap.xml` (200, one URL) were found and read correctly. **This half of the test passes.**

**Search.** As before, the site was not in the first 10 results of any question, nor for the quoted query `"Livability Atlas" where should I live map`. The results were nearly the same as in the baseline, question by question: MyLondon again came up most often (questions 2, 3, 5, 6, 10), and questions 1, 4, 7 and 8 again found only articles. A few new tools appeared further down for question 10 (CommuteCompass, best-place-to-live-prod.web.app, the Area Assure add-on), and a personal GitHub Pages analysis of where to buy appeared at 12 for question 3.

This was expected: a search engine finds the new words only after it crawls the page again, and nothing has asked it to yet. The next run is after the owner's Search Console steps below, once the URL inspection shows the page indexed. Success then is the site in the first 10 for its own name (11) and for some of the questions in its own framing (2, 3, 5, 6, 10).

### After Google indexed the page: 2026-11-29

The owner verified the site in Search Console with the HTML file method (#151: `web/public/google56f3d4443af7bee7.html`, which `e2e/search.spec.ts` checks, so it is not removed by mistake) and submitted `sitemap.xml` (status: Success). URL inspection then said "URL is on Google": the page is indexed, served over HTTPS, and Google found one valid `Dataset` in its structured data. That `Dataset` is new in #141, so Google indexed the new page, not the old one.

**Search.** The same 11 questions, the same brief: the site was still not in the first 10 results of any question, nor for its own name in two queries. The results were nearly the same as in the two runs before, often position for position, which suggests that the search tool the subagent uses draws on its own index, not Google's, and that this index had not yet crawled the page again. So this run does not test whether Google shows the site; it tests whether an AI assistant's own search does, and that one lags.

**Next run.** In a few weeks, once the search tool's index has caught up. Then also search Google itself for questions 11 and 10, and look at Search Console's **Performance** report, which shows the real queries that brought up the site.

## The owner's steps

- **Google Search Console:** done on 2026-11-29: a URL-prefix property for `https://yi-li-yang.github.io/Livability-Atlas/`, verified by the HTML file, with `sitemap.xml` submitted and the page indexed.
- **Bing Webmaster Tools** (optional, open): import the property from Search Console at <https://www.bing.com/webmasters>. DuckDuckGo and several AI assistants take their web results from Bing.
- **The repository's description and topics** (open), with `gh repo edit` and the owner's go-ahead. Proposed description: "Find the London area that fits your life: every area scored by how you live and what you put first". Homepage: the live site. Topics: `london`, `map`, `livability`, `open-data`, `housing`, `neighbourhoods`.
