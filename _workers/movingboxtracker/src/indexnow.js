const KEY_FORMAT = /^[A-Za-z0-9-]{8,128}$/;
const INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow";
const SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9";
const REQUEST_TIMEOUT_MS = 10_000;
// Leave room for the sitemap, IndexNow POST and D1 on the Workers Free plan.
const MAX_CHECKS_PER_RUN = 40;
const PUBLIC_PATH = /^(?:\/|\/[a-z0-9-]+\/|\/printables\/[a-z0-9-]+\.pdf)$/;
const PRIVATE_PATH = /^\/(?:agents|b)(?:\/|$)/;
const NOINDEX = /\b(?:noindex|none)\b/i;

export function indexNowKeyResponse(path, method, key) {
  if (!key || !KEY_FORMAT.test(key) || path !== `/${key}.txt`) return null;
  return new Response(method === "HEAD" ? null : key, {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
  });
}

function publicSitemapEntries(xml, host) {
  // The site's sitemap is a single hand-authored urlset with plain loc and lastmod elements.
  const urlset = xml.match(/<urlset\b([^>]*)>([\s\S]*)<\/urlset>\s*$/);
  if (!urlset || !urlset[1].includes(`xmlns="${SITEMAP_NAMESPACE}"`)) {
    throw new Error("IndexNow sitemap is not a sitemap urlset");
  }

  const entries = new Map();
  const base = `https://${host}`;
  for (const [, entry] of urlset[2].matchAll(/<url>([\s\S]*?)<\/url>/g)) {
    const loc = entry.match(/<loc>\s*([^<]*?)\s*<\/loc>/)?.[1];
    if (!loc?.startsWith(base + "/")) continue;
    const path = loc.slice(base.length);
    if (!PUBLIC_PATH.test(path) || PRIVATE_PATH.test(path)) continue;
    entries.set(loc, { loc, path, lastmod: entry.match(/<lastmod>\s*([^<]*?)\s*<\/lastmod>/)?.[1] ?? "" });
  }
  return entries;
}

async function isIndexable(entry, upstream, request) {
  const pdf = entry.path.endsWith(".pdf");
  const response = await request(upstream + entry.path, {
    method: pdf ? "HEAD" : "GET",
    redirect: "manual",
    cache: "no-store",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  const contentType = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
  if (response.status !== 200 || contentType !== (pdf ? "application/pdf" : "text/html") ||
      NOINDEX.test(response.headers.get("X-Robots-Tag") ?? "")) {
    await response.body?.cancel();
    return false;
  }
  if (pdf) return true;

  let indexable = true;
  const checked = new HTMLRewriter().on("head meta", {
    element(meta) {
      const name = meta.getAttribute("name")?.toLowerCase();
      if ((name === "robots" || name === "bingbot") && NOINDEX.test(meta.getAttribute("content") ?? "")) {
        indexable = false;
      }
    },
  }).on("head link", {
    element(link) {
      const rel = link.getAttribute("rel")?.toLowerCase();
      if (rel === "canonical" && link.getAttribute("href") !== entry.loc) indexable = false;
    },
  }).transform(response);

  await checked.body.pipeTo(new WritableStream());
  return indexable;
}

export async function notifyIndexNow(env, { host, origin, prefix }, request = fetch) {
  const key = env.INDEXNOW_KEY;
  if (!key || !KEY_FORMAT.test(key)) return;

  const upstream = origin + prefix;
  const sitemap = await request(upstream + "/sitemap.xml", {
    redirect: "manual",
    cache: "no-store",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  if (sitemap.status !== 200) {
    await sitemap.body?.cancel();
    throw new Error(`IndexNow sitemap returned HTTP ${sitemap.status}`);
  }

  const entries = publicSitemapEntries(await sitemap.text(), host);
  const { results } = await env.DB.prepare("SELECT url, lastmod FROM indexnow_submissions").all();
  const submitted = new Map(results.map(({ url, lastmod }) => [url, lastmod]));
  const ready = [];
  const changed = [...entries.values()].filter(({ loc, lastmod }) => submitted.get(loc) !== lastmod);

  for (const entry of changed.slice(0, MAX_CHECKS_PER_RUN)) {
    try {
      if (await isIndexable(entry, upstream, request)) ready.push(entry);
    } catch {
      // A failed origin check for one URL can be retried without holding up other pages.
      console.warn("IndexNow could not verify a published URL");
    }
  }

  if (ready.length === 0) return;
  const response = await request(INDEXNOW_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json; charset=utf-8" },
    redirect: "error",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    body: JSON.stringify({
      host,
      key,
      keyLocation: `https://${host}/${key}.txt`,
      urlList: ready.map(({ loc }) => loc),
    }),
  });
  await response.body?.cancel();
  if (response.status !== 200 && response.status !== 202) {
    throw new Error(`IndexNow returned HTTP ${response.status}`);
  }

  const save = env.DB.prepare(
    "INSERT INTO indexnow_submissions (url, lastmod) VALUES (?, ?) " +
    "ON CONFLICT(url) DO UPDATE SET lastmod = excluded.lastmod",
  );
  await env.DB.batch(ready.map(({ loc, lastmod }) => save.bind(loc, lastmod)));
  console.log({ event: "indexnow.accepted", count: ready.length, status: response.status });
}
