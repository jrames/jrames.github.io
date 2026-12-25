import assert from "node:assert/strict";
import test from "node:test";
import site from "../src/index.js";
import { FakeR2 } from "../../agent-admin/test/fake-r2.js";

const KITS = new FakeR2();
await KITS.put("live/jo-li/index.html", "live page", { httpMetadata: { contentType: "text/html" } });
await KITS.put("live/jo-li/moving-checklist.pdf", "pdf", { httpMetadata: { contentType: "application/pdf" } });
await KITS.put("drafts/sam/index.html", "draft page", { httpMetadata: { contentType: "text/html" } });
await KITS.put("kits/jo-li.json", "{}", {});

const upstream = [];
globalThis.fetch = async (url) => { upstream.push(url); return new Response("github", { status: 200 }); };
const get = (path, init) => site.fetch(new Request(`https://movingboxtracker.com${path}`, init), { KITS });

test("published kits are served and kept out of search", async () => {
  const page = await get("/agents/jo-li/");
  assert.equal(await page.text(), "live page");
  assert.equal(page.headers.get("X-Robots-Tag"), "noindex");
  assert.equal((await get("/agents/jo-li/moving-checklist.pdf")).headers.get("Content-Type"), "application/pdf");
  assert.equal((await get("/agents/jo-li")).headers.get("Location"), "https://movingboxtracker.com/agents/jo-li/");
  assert.equal(await (await get("/agents/jo-li/", { method: "HEAD" })).text(), "");
});

test("drafts, records, and other pages fall through to the site", async () => {
  for (const path of ["/agents/sam/", "/agents/michael-lockridge/", "/agents/jo-li/../../kits/jo-li.json", "/moving-checklist/"]) {
    assert.equal(await (await get(path)).text(), "github", path);
  }
  assert.equal(upstream.length, 4);
});
