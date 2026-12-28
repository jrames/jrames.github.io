import assert from "node:assert/strict";
import test from "node:test";
import site from "../src/index.js";
import { FakeR2 } from "../../agent-admin/test/fake-r2.js";

let status = 404;
globalThis.fetch = async () => new Response("blog page", { status });
const get = (path, init) => site.fetch(new Request(`https://movingboxtracker.com${path}`, init), { KITS: new FakeR2() });

test("a missing page shows this site's own 404, never the blog's", async () => {
  status = 404;
  const response = await get("/nope/");
  const html = await response.text();
  assert.equal(response.status, 404);
  assert.match(response.headers.get("Content-Type"), /text\/html/);
  assert.equal(response.headers.get("X-Robots-Tag"), "noindex");
  assert.match(html, /couldn't find that page/);
  assert.doesNotMatch(html, /blog page/);
});

test("an offline agent kit gets its own message and is never cached", async () => {
  status = 404;
  const response = await get("/agents/john-smith/");
  assert.match(await response.text(), /moving kit isn't available/);
  assert.equal(response.headers.get("Cache-Control"), "no-store");
  assert.equal(await (await get("/agents/john-smith/", { method: "HEAD" })).text(), "");
});

test("the address is never echoed into the page", async () => {
  status = 404;
  assert.doesNotMatch(await (await get("/agents/%3Cscript%3Ealert(1)%3C/script%3E/")).text(), /alert\(1\)/);
});

test("other responses pass through unchanged", async () => {
  for (status of [200, 500]) {
    const response = await get("/moving-checklist/");
    assert.equal(response.status, status);
    assert.equal(await response.text(), "blog page");
  }
});
