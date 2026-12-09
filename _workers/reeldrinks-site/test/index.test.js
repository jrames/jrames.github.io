import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { rewriteLocation } from "../src/index.js";

function withUpstream(handler, run) {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => { calls.push({ url, init }); return handler(url, init); };
  return run(calls).finally(() => { globalThis.fetch = original; });
}

test("serves pages from the GitHub Pages prefix", () => withUpstream(
  () => new Response("<html>", { status: 200, headers: { "Content-Type": "text/html", "X-GitHub-Request-Id": "x", "Set-Cookie": "a=b" } }),
  async calls => {
    const response = await worker.fetch(new Request("https://reeldrinks.xyz/support/?ref=share"));
    assert.equal(response.status, 200);
    assert.equal(calls[0].url, "https://www.jefframes.com/reel-drinks/support/?ref=share");
    assert.equal(response.headers.get("X-GitHub-Request-Id"), null);
    assert.equal(response.headers.get("Set-Cookie"), null);
  }));

test("the home page maps to /reel-drinks/", () => withUpstream(
  () => new Response("ok"),
  async calls => {
    await worker.fetch(new Request("https://reeldrinks.xyz/"));
    assert.equal(calls[0].url, "https://www.jefframes.com/reel-drinks/");
  }));

test("www and http go to the canonical host", async () => {
  for (const url of ["https://www.reeldrinks.xyz/press-kit/", "http://reeldrinks.xyz/press-kit/"]) {
    const response = await worker.fetch(new Request(url));
    assert.equal(response.status, 301);
    assert.equal(response.headers.get("Location"), "https://reeldrinks.xyz/press-kit/");
  }
});

test("old beta privacy page and /beta redirect", async () => {
  const privacy = await worker.fetch(new Request("https://reeldrinks.xyz/privacy.html"));
  assert.equal(privacy.status, 301);
  assert.equal(privacy.headers.get("Location"), "https://reeldrinks.xyz/privacy/");
  const beta = await worker.fetch(new Request("https://reeldrinks.xyz/beta"));
  assert.equal(beta.status, 302);
  assert.equal(beta.headers.get("Location"), "https://beta.reeldrinks.xyz/");
});

test("only GET and HEAD reach the origin", async () => {
  const response = await worker.fetch(new Request("https://reeldrinks.xyz/api/unlock", { method: "POST" }));
  assert.equal(response.status, 405);
});

test("GitHub Pages redirects stay on this host", () => withUpstream(
  () => new Response(null, { status: 301, headers: { Location: "https://www.jefframes.com/reel-drinks/support/" } }),
  async () => {
    const response = await worker.fetch(new Request("https://reeldrinks.xyz/support"));
    assert.equal(response.status, 301);
    assert.equal(response.headers.get("Location"), "https://reeldrinks.xyz/support/");
  }));

test("redirects elsewhere on jefframes.com are left alone", () => {
  const url = new URL("https://reeldrinks.xyz/");
  assert.equal(rewriteLocation("https://www.jefframes.com/reel-drinks-old/", url), "https://www.jefframes.com/reel-drinks-old/");
  assert.equal(rewriteLocation("https://www.jefframes.com/reel-drinks", url), "https://reeldrinks.xyz/");
});
