# Moving Box Tracker search indexing

## Deploy IndexNow

From `_workers/movingboxtracker/`:

1. Run `npm ci` and `npm test`.
2. Apply the migration to the existing Worker database with `npx wrangler d1 migrations apply movingboxtracker-signups --remote`.
3. Generate a dedicated IndexNow key, for example with `uuidgen`. Run `npx wrangler secret put INDEXNOW_KEY` and paste the key at the prompt.
4. Run `npm run deploy`. Check that `https://movingboxtracker.com/<key>.txt` returns HTTP 200 and the exact key as plain text.
5. After the next cron run, check Workers Logs for `indexnow.accepted` and the IndexNow tab in Bing Webmaster Tools for submissions. IndexNow reports HTTP 202 while key validation is pending. URL Inspection shows Bing's crawl and index status.

[Cloudflare Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/) · [IndexNow protocol](https://www.indexnow.org/documentation)

The cron runs daily at 09:17 UTC (03:17 CST or 04:17 CDT). The first configured run submits the currently published, indexable URLs in the Box Tracker sitemap. Future runs submit new entries or URLs whose `lastmod` changed. When publishing an update, update that URL's `lastmod` in `box-tracker/sitemap.xml` in the same commit. Use a timestamp with timezone when publishing more than one update on the same date. An entry with no `lastmod` is eligible when it first appears.

The Worker reads the published sitemap and confirms HTTP 200 and the expected content type at the GitHub Pages origin. Eligible URLs are canonical HTTPS homepage and top-level pages, plus public PDFs under `/printables/`. QR routes, branded agent routes, redirects, pages with a different canonical URL, and pages marked `noindex` are excluded. The only public IndexNow route serves the ownership file. Accepted URL versions are recorded in D1, so later runs skip them. Rejected requests and URLs that cannot yet be verified remain eligible for a later run. Removed URLs are outside this workflow's scope.

## Set up Bing Webmaster Tools

1. Open [Bing Webmaster Tools](https://www.bing.com/webmasters/) and import the verified `movingboxtracker.com` property from Google Search Console.
2. Open Sitemaps and confirm `https://movingboxtracker.com/sitemap.xml` was imported. Submit it if it is absent.
3. Open URL Submission for `movingboxtracker.com` and submit the homepage and public guide page URLs from the sitemap. Include the comparison page once it is live.
4. Check Bing with the query `site:movingboxtracker.com` after Bing has had time to crawl. Use URL Inspection for specific URLs and the IndexNow tab to see notification activity.

[Bing site verification](https://www2.bing.com/webmasters/help/add-and-verify-site-12184f8b) · [Sitemaps](https://www2.bing.com/webmasters/help/sitemaps-3b5cf6ed) · [URL Submission](https://www.bing.com/webmasters/help/URL-Submission-62f2860b) · [URL Inspection](https://www.bing.com/webmasters/help/url-inspection-55a30305)
