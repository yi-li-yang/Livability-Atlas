# Livability Atlas

![Livability Atlas preview: London's areas coloured by a score built from your own weights, with the top ten numbered; choosing a starting preset recolours the map](docs/preview-anim.webp)

**Find the London area that fits your life.**

Livability Atlas is a free, open-source map of London that scores every part of the city by what matters to you. That means how you live (a quiet street or nightlife, a bike, a dog), your stage of life (a student, a young family, retired) and what you put first (a short commute, good schools, a low rent, your community).

Start from a preset, such as Student, Family with children or Retired, or set your own weights and hard limits. The map then colours London from worse to better for you, a ranked list names the best neighbourhoods, and each score shows its reasons, one layer of detail at a time. Every number comes from open data. Your choices stay in your browser. **Open the map at <https://yi-li-yang.github.io/Livability-Atlas/>.**

> **Status: live, London only.** The data pipeline builds London's data bundle of 15 factors and checks each build with a QA report. The web app scores its 16,668 hex cells in the browser, on a desktop or a phone. Other cities are not planned. [docs/progress.md](docs/progress.md) shows the current state.

## New here?

1. [Glossary](docs/glossary.md): the project's terms in plain words.
2. [Vision](docs/vision.md): what the map is for, its goals, and what it leaves out.
3. [Architecture](docs/architecture.md): how the data pipeline, the data bundles and the web app fit together.
4. [Decisions](docs/decisions.md): every project decision, with its reasons and history.

The full index of documents is in [docs/README.md](docs/README.md).

## How it works

1. An offline **data pipeline** in Python downloads open datasets and computes measured indicators for every hex cell of London.
2. It publishes London's **data bundle** as static files.
3. The **web app** loads the data bundle and scores every hex cell in the user's browser. A user's preferences and places never leave their device.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licences

| What | Licence |
| --- | --- |
| Code | [AGPL-3.0](LICENSE). Outside contributions need a contributor licence agreement (CLA) |
| Documentation | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Data bundles | Each dataset's own licence, e.g. ODbL for data derived from OpenStreetMap. The factor catalogue will list every dataset with its licence and attribution |
