import { handleAndroidSignup } from "./android-signup.js";
import { indexNowKeyResponse, notifyIndexNow } from "./indexnow.js";
import { notFoundPage } from "./not-found.js";

const CANONICAL_HOST = "movingboxtracker.com";
const ORIGIN = "https://www.jefframes.com";
const ORIGIN_PREFIX = "/box-tracker";

// Box labels printed by the app encode https://movingboxtracker.com/b/<box UUID>. With the
// app installed, iOS opens the box; without it, the visitor gets the landing page below.
const APP_ID = "V9Y8CR6448.com.jefframes.movingboxtracker";
const APP_STORE_URL = "https://apps.apple.com/us/app/moving-box-tracker-find-items/id6762944912?pt=119038783&ct=label&mt=8";
const AASA_PATHS = new Set(["/.well-known/apple-app-site-association", "/apple-app-site-association"]);
const AASA = JSON.stringify({
  applinks: {
    details: [{ appIDs: [APP_ID], components: [{ "/": "/b/*", comment: "Box label QR codes" }] }],
  },
});

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.hostname !== CANONICAL_HOST || url.protocol !== "https:") {
      url.hostname = CANONICAL_HOST;
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    if (url.pathname === "/android/signup") return handleAndroidSignup(request, env);

    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method Not Allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }

    const keyResponse = indexNowKeyResponse(url.pathname, request.method, env.INDEXNOW_KEY);
    if (keyResponse) return keyResponse;

    if (AASA_PATHS.has(url.pathname)) {
      // Apple's CDN requires a direct 200 with a JSON content type and no redirects.
      return new Response(request.method === "HEAD" ? null : AASA, {
        headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=3600" },
      });
    }

    if (url.pathname === "/b" || url.pathname.startsWith("/b/")) {
      return new Response(request.method === "HEAD" ? null : LABEL_PAGE, {
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": "public, max-age=3600",
          // Every label has its own URL; none of them should be indexed.
          "X-Robots-Tag": "noindex",
        },
      });
    }

    const kit = await agentKit(request, env, url);
    if (kit) return kit;

    const upstream = new URL(ORIGIN_PREFIX + url.pathname + url.search, ORIGIN);
    const response = await fetch(upstream.toString(), {
      method: request.method,
      headers: forwardedHeaders(request.headers),
      redirect: "manual",
      cf: { cacheTtl: 300, cacheEverything: true },
    });

    if (response.status === 404) {
      await response.body?.cancel();
      return notFoundPage(request, url.pathname);
    }

    // GitHub Pages redirects (e.g. adding a trailing slash) point at its own host; keep
    // visitors on this domain instead.
    const location = response.headers.get("Location");
    if (location) {
      return Response.redirect(rewriteLocation(location, url), response.status);
    }

    const headers = new Headers(response.headers);
    for (const name of ["Set-Cookie", "X-GitHub-Request-Id", "X-Served-By", "X-Fastly-Request-ID"]) {
      headers.delete(name);
    }
    return new Response(response.body, { status: response.status, headers });
  },

  async scheduled(_controller, env) {
    await notifyIndexNow(env, { host: CANONICAL_HOST, origin: ORIGIN, prefix: ORIGIN_PREFIX });
  },
};

const KIT_PATH = /^\/agents\/([a-z0-9-]+)(?:\/([a-z0-9-]+\.(?:html|pdf|jpg|png))?)?$/;

/** Agent pages published from the admin site live in R2. Anything not there, including the
 *  pages committed to the repo, falls through to GitHub Pages. */
async function agentKit(request, env, url) {
  const [, slug, file] = url.pathname.match(KIT_PATH) ?? [];
  if (!slug) return null;
  const object = await env.KITS.get(`live/${slug}/${file ?? "index.html"}`, { onlyIf: request.headers });
  if (!object) return null;
  if (!file && !url.pathname.endsWith("/")) {
    await object.body?.cancel();
    return Response.redirect(`${url.origin}/agents/${slug}/${url.search}`, 301);
  }
  const headers = new Headers({
    "Cache-Control": "public, max-age=300",
    ETag: object.httpEtag,
    "X-Content-Type-Options": "nosniff",
    // One agent's page for their own clients, not a search result.
    "X-Robots-Tag": "noindex",
  });
  object.writeHttpMetadata(headers);
  // R2 leaves out the body when the visitor's copy is still current.
  if (!object.body) return new Response(null, { status: 304, headers });
  return new Response(request.method === "HEAD" ? null : object.body, { headers });
}

// Range is required for Safari to play the demo video; the conditional headers keep
// revalidation cheap.
const FORWARDED_HEADERS = ["Range", "If-None-Match", "If-Modified-Since", "Accept", "Accept-Encoding", "User-Agent"];

function forwardedHeaders(incoming) {
  const headers = new Headers();
  for (const name of FORWARDED_HEADERS) {
    const value = incoming.get(name);
    if (value) headers.set(name, value);
  }
  return headers;
}

function rewriteLocation(location, requestURL) {
  const target = new URL(location, ORIGIN);
  const isOrigin = target.hostname.endsWith("jefframes.com") || target.hostname === "jrames.github.io";
  if (isOrigin && target.pathname.startsWith(ORIGIN_PREFIX)) {
    const path = target.pathname.slice(ORIGIN_PREFIX.length) || "/";
    return new URL(path + target.search, `https://${requestURL.hostname}`).toString();
  }
  return target.toString();
}

// The box ID in the path is never read or logged: GoatCounter counts every label scan as /b/.
const LABEL_PAGE = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex" />
  <title>This box was packed with Moving Box Tracker</title>
  <meta name="description" content="Scan a box label to see what's inside. Moving Box Tracker keeps an inventory of every box, with printable QR labels." />
  <meta name="apple-itunes-app" content="app-id=6762944912" />
  <link rel="icon" href="/assets/app/app-icon.png" />
  <script>window.goatcounter = { path: function () { return location.host + "/b/" } }</script>
  <script data-goatcounter="https://jefframes.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
  <style>
    :root { --ink: #161718; --muted: #4f5156; --canvas: #f7f6f3; --surface: #fff; --warm-deep: #6f3f10; }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 32px 24px;
      color: var(--ink); background: var(--canvas);
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", sans-serif;
      font-size: 17px; line-height: 1.55; -webkit-font-smoothing: antialiased;
    }
    main {
      width: min(460px, 100%); padding: 40px 32px; text-align: center; background: var(--surface);
      border-radius: 32px; box-shadow: 0 24px 70px rgba(30, 27, 22, .10);
    }
    .icon { width: 88px; height: 88px; margin: 0 auto 24px; border-radius: 20px; box-shadow: 0 8px 22px rgba(122, 77, 28, .2); }
    .eyebrow { margin: 0 0 10px; color: var(--warm-deep); font-size: .94rem; font-weight: 760; letter-spacing: .12em; text-transform: uppercase; }
    h1 { margin: 0; font-size: 1.9rem; line-height: 1.1; letter-spacing: -.04em; }
    p { margin: 16px 0 0; color: #4f5155; }
    .badge { display: inline-block; margin-top: 28px; }
    .badge img { height: 52px; width: auto; display: block; }
    .note { margin-top: 24px; color: var(--muted); font-size: 1rem; }
    .note a { color: inherit; }
  </style>
</head>
<body>
  <main>
    <img class="icon" src="/assets/app/app-icon.png" alt="" width="88" height="88" />
    <p class="eyebrow">Scanned a box label</p>
    <h1>This box was packed with Moving Box Tracker</h1>
    <p>The person who packed it can open this label in the app to see exactly what's inside. Get the app to pack, label, and find everything in your own move.</p>
    <a class="badge" data-goatcounter-click="app-store-label" href="${APP_STORE_URL.replaceAll("&", "&amp;")}"><img src="/assets/app/appstore-badge.svg" alt="Download on the App Store" /></a>
    <p class="note">Free to organize unlimited boxes. <a href="/">More about Moving Box Tracker</a></p>
    <p class="note">The app is for iPhone and iPad. On Android? <a data-goatcounter-click="android-label" href="/android/?from=label">Get notified</a></p>
  </main>
</body>
</html>
`;
