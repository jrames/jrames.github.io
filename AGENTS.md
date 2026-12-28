# CLAUDE.md

## Project Overview

Personal blog for Jeff Rames, hosted on GitHub Pages at jefframes.com. Intentionally barebones — a simple Jekyll site for writing posts, not a complex web app.

## Tech Stack

- **Jekyll 4.4** static site generator with the **minima** theme
- GitHub Pages hosting (public repo required)
- Custom domain via CNAME (www.jefframes.com)
- GoatCounter for analytics
- Font Awesome 6.5 for social icons (loaded via CDN)

## Project Structure

- `_posts/` — Blog posts in markdown (GFM). Named `YYYY-MM-DD-slug.md`
- `_layouts/default.html` — Single custom layout (overrides minima)
- `_includes/head.html` — Custom head with CSS, Font Awesome, GoatCounter
- `assets/css/custom.css` — All custom styles, includes dark mode via `prefers-color-scheme`
- `assets/images/<post-slug>/` — Post images, organized by post
- `index.html` — Blog post listing (uses Liquid templates)
- `index.markdown` — Home layout entry point
- `about.markdown` — About page (still has default minima boilerplate)
- `_config.yml` — Site config, social links, build settings

## Local Development

```
bundle install
bundle exec jekyll serve
```

Site will be available at http://localhost:4000.

## Writing Posts

Posts go in `_posts/` as `YYYY-MM-DD-title-slug.md` with front matter:

```yaml
---
layout: default
title: "Post Title"
date: YYYY-MM-DD
tags: [Tag1, Tag2]
excerpt: "Short description for the post listing."
---
```

Images for a post go in `assets/images/YYYY-MM-DD-post-slug/`.

## Style Notes

- Image classes: `image-right` (float right), `image-inline` (300px default), `chart-image` (full-width chart)
- Clickable images use `<a>` wrapping with `target="_blank"`
- Captions use `<em>` immediately after an image link
- Video class: `video-right` (float right, 300px)

## Build Exclusions

The `_config.yml` excludes from the Jekyll build: README.md, Gemfile, Gemfile.lock, node_modules/, vendor/, .sass-cache/, .jekyll-cache/. Add any new non-content files to this list.

## movingboxtracker.com

`box-tracker/` is also served at https://movingboxtracker.com by the Cloudflare Worker in
`_workers/movingboxtracker/` (a pass-through to `www.jefframes.com/box-tracker/`). Edit the
pages here as usual; the Worker only needs `npm run deploy` when its own code changes. Keep
links inside `box-tracker/` relative so they work on both domains, and point `canonical` /
`og:url` at movingboxtracker.com. The printable PDFs and their preview JPGs come from
`_tools/box_tracker_printables.py` (`--previews` renders the JPGs).

SEO pages, each with a free download, an app promo, and the shared "More free moving help"
links: `printable-moving-labels/`, `moving-inventory-list/`, `how-to-label-moving-boxes/`,
`moving-checklist/`, `pcs-move-inventory/`, and `moving-box-organizing-guide/`. The guide pages share
`box-tracker/assets/css/guide.css`. A new page needs a `sitemap.xml` entry, a card in the home
page's `#guides` section, and a link in every other page's related-guides list. Update each changed
page's sitemap `lastmod` so the publishing check can notify IndexNow. See the [Worker indexing
runbook](_workers/movingboxtracker/README.md) for deployment and Bing setup.

App Store links carry `pt=119038783` (the ASC provider token) and a per-page campaign:
`ct=web-home`, `web-printable`, `web-inventory-list`, `web-label-guide`, `web-checklist`,
`web-pcs`, `web-organizing-guide`. PDF QR codes use `pdf-*` campaigns (`PROVIDER_TOKEN` in the generator). Apple
ignores `ct` without `pt`. GoatCounter click names are `app-store-<page>-<placement>` so
clicks can be read per page.

## Wallet Ready (wallet-ready/)

`wallet-ready/` is the hand-written marketing site for the unreleased Wallet Ready iPhone app, served at
https://www.jefframes.com/wallet-ready/. Internal links are relative; canonical, `og:url`, JSON-LD and
`sitemap.xml` use that URL. Pages: home, `guides/` (hub), `guides/lost-wallet-checklist/`,
`guides/prepare-your-wallet/`, `guides/identity-protection/`, and `privacy/`, sharing
`wallet-ready/assets/style.css`. GoatCounter uses `jefframes.goatcounter.com` with host-prefixed paths,
as on the Box Tracker pages. A new guide needs a `sitemap.xml` entry and a card on the home page and
the guides hub.

The guides cite dated primary sources (FTC, CFPB, USA.gov, NAIC) and stay conservative: U.S.-only, no
issuer names, no legal dollar limits or deadlines. Re-check sources before changing claims and update the
"Sources checked" dates. The app isn't on the App Store yet, so there's no App Store link; keep app claims
in step with `../WalletReady/docs/` (no full card numbers, PINs or passwords; data stays on the iPhone).

Screenshots in `wallet-ready/assets/screenshots/` are real simulator captures (iPhone 17 Pro, 640px-wide
WebP) with made-up data: no real bank names, and 555-01xx phone numbers. To retake them, put a
`PersistedState` JSON at `tmp/WalletReadyUITests-<id>.json` in the app's data container and launch with
`SIMCTL_CHILD_WALLET_READY_UI_TEST_STATE_ID=<id>`.
