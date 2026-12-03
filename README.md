# YardageEye — complete Full-stack app command-line tool example app

YardageEye is a single-file, standard-library-only Python command-line tool for quilt fabric inventory: it tracks bolts by colorway (add, list, use, restock) in a JSON store that lives next to the script, computes a s…. That's **YardageEye** — a Apache-2.0-licensed, open-source command-line tool in Full-stack app you can self-host and modify freely. Fork YardageEye, run it, or [remix it on cenius.ai](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp) for a custom YardageEye build with full rebrand rights.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![YardageEye demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[See it in action](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp)** — full demo on the project page · [MP4](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="YardageEye command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="YardageEye command-line tool screenshot 2"/>

## Features

- Bolt stock by colorway
- Cut-list calculator from block dimensions
- Low-yardage restock flags
- Local JSON persistence alongside the tool
- Configurable defaults
- Cut list versus stock check

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Architecture

Open the repo and you'll find a complete Full-stack app application (23 files). Top-level layout: `tests/`. Dependency management and data seeding are both handled by `./install.sh` — run it once, then start the server. See [`INSTALL.md`](INSTALL.md) for complete setup instructions.

## Usage guide

Everything below is copy-pasteable and runs offline. Output shown is real; the store in the
examples is `./yardageeye-data.json` unless a command passes `--store`.

### 1. Stock a colorway

```console
$ python3 yardageeye.py add --colorway "Kona Sky" --yards 3
Added 3 yd to Kona Sky - 3 yd on hand
New bolt in the store.

$ python3 yardageeye.py add --colorway "kona sky" --yards 2
Added 2 yd to Kona Sky - 5 yd on hand
Topped up the existing bolt.
```

Colorways are keyed case-insensitively and the **first spelling is kept**, so `kona sky`
tops up `Kona Sky` instead of creating a duplicate row.

A per-bolt threshold overrides the stored default for that colorway:

```console
$ python3 yardageeye.py add --colorway "Grunge Matcha" --yards 0.7 --low 1.5
Added 0.7 yd to Grunge Matcha - 0.7 yd on hand
At or below 1.5 yd - see: yardageeye.py low
```

### 2. Read the shelf

```console
$ python3 yardageeye.py list
Bolts on hand
Colorway                 On hand  Low at  Status
────────────────────────────────────────────────
Bella Solid Charcoal        6 yd    2 yd  ok
Grunge Matcha             0.7 yd  1.5 yd  LOW
Kona Sky                    5 yd    2 yd  ok
Kona Snow                1.75 yd    2 yd  LOW
────────────────────────────────────────────────
4 bolts - 2 low - low threshold 2 yd - store: /home/you/yardageeye-data.json
```

An empty shelf is a normal state, not an error:

```console
$ python3 yardageeye.py list
No bolts yet - add one with: yardageeye.py add --colorway Kona Sky --yards 3
```

### 3. Price a cut list

_Full guide: [`USAGE.md`](USAGE.md)_

## FAQ

### What's the quickest way to self-host YardageEye?

Everything you need ships in this repo: clone it, run `./install.sh` to install dependencies and seed demo data, then follow [`INSTALL.md`](INSTALL.md) to start it. No external services required.

### What technologies are in YardageEye's stack?

Full-stack app end-to-end. Every file you need to run the app is here in this repository — code, configuration, seed data. Highlights include configurable defaults.

### What if I want to add features to YardageEye without coding?

Non-developers can use [cenius.ai](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp) to make changes. Describe your goal in everyday language and the platform delivers an updated, ready-to-run project — zero coding on your part.

### Is white-labeling YardageEye allowed?

White-labeling is supported: fork the MIT-licensed source and rebrand it yourself, or use [cenius.ai](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp) to make changes in a guided workspace — platform modifications come with full rebrand rights.

### Is it OK to ship YardageEye as part of a product?

It is. Apache-2.0 licensing means you can build a product on it, sell it, or use it inside a company with no fees. Details: [LICENSE](LICENSE).

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix YardageEye on the marketplace](https://cenius.ai/marketplace/p/yardageeye?ref=gh&utm_campaign=yardageeye-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
