import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";
import { notifyIndexNow } from "../src/indexnow.js";

const site = { host: "movingboxtracker.com", origin: "https://www.jefframes.com", prefix: "/box-tracker" };
const base = `https://${site.host}`;
const upstream = site.origin + site.prefix;
const key = "test-indexnow-key";
const endpoint = "https://api.indexnow.org/indexnow";

function setup(t, { pages, previous = [], statuses = [200], responses = {}, headTags = {} }) {
  const records = new Map(previous);
  const DB = {
    prepare(sql) {
      return sql.startsWith("SELECT")
        ? { all: async () => ({ results: [...records].map(([url, lastmod]) => ({ url, lastmod })) }) }
        : { bind: (url, lastmod) => [url, lastmod] };
    },
    async batch(rows) {
      for (const [url, lastmod] of rows) records.set(url, lastmod);
    },
  };
  const requests = [];
  const payloads = [];
  const tags = new WeakMap();
  class MockHTMLRewriter {
    handlers = new Map();
    on(selector, { element }) {
      this.handlers.set(selector, element);
      return this;
    }
    transform(response) {
      for (const [selector, attributes] of tags.get(response) ?? []) {
        this.handlers.get(selector)({ getAttribute: (name) => attributes[name] ?? null });
      }
      return response;
    }
  }
  Object.defineProperty(globalThis, "HTMLRewriter", { value: MockHTMLRewriter, configurable: true });
  t.after(() => Reflect.deleteProperty(globalThis, "HTMLRewriter"));
  const xml = `<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${pages.map(([path, date]) =>
    `<url><loc>${path.startsWith("/") ? base + path : path}</loc>${date ? `<lastmod>${date}</lastmod>` : ""}</url>`
  ).join("")}</urlset>`;

  async function request(url, options) {
    requests.push([url, options.method]);
    if (url === upstream + "/sitemap.xml") return new Response(xml);
    if (url === endpoint) {
      assert.equal(options.method, "POST");
      assert.equal(options.redirect, "error");
      assert.equal(options.headers["Content-Type"], "application/json; charset=utf-8");
      payloads.push(JSON.parse(options.body));
      return new Response(null, { status: statuses.shift() });
    }
    assert.ok(url.startsWith(upstream + "/"));
    const path = url.slice(upstream.length);
    const pdf = path.endsWith(".pdf");
    const response = new Response(pdf ? null : "<!doctype html><html></html>", {
      headers: { "Content-Type": pdf ? "application/pdf" : "text/html; charset=utf-8" },
      ...responses[path],
    });
    tags.set(response, headTags[path]);
    return response;
  }

  return { run: () => notifyIndexNow({ DB, INDEXNOW_KEY: key }, site, request), records, requests, payloads };
}

test("serves only the configured root verification file and supports HEAD", async (t) => {
  const originFetch = t.mock.method(globalThis, "fetch", async () => new Response("origin", { status: 404 }));
  const keyPath = `/${key}.txt`;
  const env = { INDEXNOW_KEY: key };
  const get = await worker.fetch(new Request(base + keyPath), env);
  assert.equal(get.status, 200);
  assert.equal(get.headers.get("Content-Type"), "text/plain; charset=utf-8");
  assert.equal(await get.text(), key);
  const head = await worker.fetch(new Request(base + keyPath, { method: "HEAD" }), env);
  assert.equal(head.status, 200);
  assert.equal(head.body, null);
  assert.equal((await worker.fetch(new Request(base + keyPath, { method: "POST" }), env)).status, 405);
  assert.equal((await worker.fetch(new Request("https://www." + site.host + keyPath), env)).headers.get("Location"),
    base + keyPath);
  assert.equal((await worker.fetch(new Request(base + "/wrong.txt"), env)).status, 404);
  assert.equal((await worker.fetch(new Request(base + keyPath), {})).status, 404);
  assert.deepEqual(originFetch.mock.calls.map(({ arguments: args }) => args[0]), [upstream + "/wrong.txt", upstream + keyPath]);
});

test("does nothing when the verification key is absent or invalid", async () => {
  for (const INDEXNOW_KEY of [undefined, "too.short"]) {
    await notifyIndexNow({ INDEXNOW_KEY }, site, () => assert.fail("unexpected request"));
  }
});

test("submits current public URLs once and skips unchanged entries", async (t) => {
  const { payloads, requests, run } = setup(t, { pages: [["/", "2026-11-19"], ["/guide/"], ["/printables/guide.pdf"]] });
  await run();
  await run();
  assert.deepEqual(payloads, [{
    host: site.host, key, keyLocation: `${base}/${key}.txt`,
    urlList: [base + "/", base + "/guide/", base + "/printables/guide.pdf"],
  }]);
  assert.ok(requests.some(([url, method]) => url === upstream + "/printables/guide.pdf" && method === "HEAD"));
});

test("submits only new and changed URLs after the first run", async (t) => {
  const { payloads, records, run } = setup(t, {
    pages: [["/", "2026-11-20"], ["/guide/"], ["/comparison/", "2026-11-20"]],
    previous: [[base + "/", "2026-11-19"], [base + "/guide/", ""], [base + "/removed/", "2026-11-19"]],
    statuses: [202],
  });
  await run();
  assert.deepEqual(payloads.map(({ urlList }) => urlList), [[base + "/", base + "/comparison/"]]);
  assert.equal(records.get(base + "/comparison/"), "2026-11-20");
});

test("keeps private, noncanonical and unverified entries out of the submission", async (t) => {
  const { payloads, requests, run, records } = setup(t, {
    pages: [
      ["/b/"], ["/b/dummy"], ["/agents/"], ["/agents/one/"], ["/agents/one/file.pdf"],
      ["/android/signup"], ["https://www.movingboxtracker.com/"], ["https://example.com/guide/"],
      ["/?from=label"], ["/guide/#section"], ["/redirect/"], ["/unpublished/"], ["/meta/"],
      ["/canonical/"], ["/header/"], ["/guide/"], ["/guide/"],
    ],
    responses: {
      "/redirect/": { status: 302, headers: { Location: base + "/guide/" } },
      "/unpublished/": { status: 404 },
      "/header/": { headers: { "Content-Type": "text/html", "X-Robots-Tag": "bingbot: noindex" } },
    },
    headTags: {
      "/meta/": [["head meta", { name: "Bingbot", content: "noindex" }]],
      "/canonical/": [["head link", { rel: "canonical", href: base + "/guide/" }]],
    },
  });
  await run();
  assert.deepEqual(payloads.map(({ urlList }) => urlList), [[base + "/guide/"]]);
  assert.ok(requests.every(([url]) => !url.startsWith(upstream + "/b/") && !url.startsWith(upstream + "/agents/")));
  assert.equal(records.size, 1);
});

test("retries a rejected submission on the next run and skips accepted changes", async (t) => {
  const { records, payloads, run } = setup(t, { pages: [["/guide/"]], statuses: [429, 200] });
  await assert.rejects(run, /HTTP 429/);
  assert.equal(records.size, 0);
  await run();
  await run();
  assert.equal(payloads.length, 2);
  assert.equal(records.get(base + "/guide/"), "");
});
