import assert from "node:assert/strict";
import test from "node:test";
import admin from "../src/index.js";
import { FakeR2 } from "./fake-r2.js";

const setup = () => ({ LOCAL_DEV: "1", KITS: new FakeR2(), ASSETS: { fetch: async () => new Response("asset") } });
const call = async (env, method, path, body, headers = { "X-Kit-Admin": "1" }) => {
  const response = await admin.fetch(new Request(`https://admin.example.com${path}`, { method, body, headers }), env);
  const type = response.headers.get("Content-Type") || "";
  return { status: response.status, body: type.includes("json") ? await response.json() : await response.text() };
};
const kit = (name, files = ["index.html", "moving-checklist.pdf"], replace) => {
  const form = new FormData();
  form.set("config", JSON.stringify({ name }));
  if (replace) form.set("replace", "1");
  for (const file of files) form.append("files", new File([`${name} ${file}`], file));
  return form;
};
const approve = JSON.stringify({ approved: true });

test("a draft stays private until it is approved and published", async () => {
  const env = setup();
  assert.equal((await call(env, "PUT", "/api/kits/jo-li", kit("Jo Li"))).status, 200);
  assert.equal((await call(env, "GET", "/preview/jo-li/")).body, "Jo Li index.html");
  assert.ok(![...env.KITS.data.keys()].some((key) => key.startsWith("live/")));
  assert.equal((await call(env, "POST", "/api/kits/jo-li/publish", "{}")).status, 400);
  assert.ok(![...env.KITS.data.keys()].some((key) => key.startsWith("live/")));
  const published = await call(env, "POST", "/api/kits/jo-li/publish", approve);
  assert.equal(published.body.kit.liveUrl, "https://movingboxtracker.com/agents/jo-li/");
  assert.ok(env.KITS.data.has("live/jo-li/index.html"));
});

test("a second agent can't take over an address in use", async () => {
  const env = setup();
  await call(env, "PUT", "/api/kits/jo-li", kit("Jo Li"));
  assert.equal((await call(env, "PUT", "/api/kits/jo-li", kit("Another Jo Li"))).status, 409);
  assert.equal((await call(env, "GET", "/preview/jo-li/")).body, "Jo Li index.html");
});

test("editing leaves the live page alone until it is published again, then drops old files", async () => {
  const env = setup();
  await call(env, "PUT", "/api/kits/jo-li", kit("Jo Li", ["index.html", "logo.png"]));
  await call(env, "POST", "/api/kits/jo-li/publish", approve);
  const edited = await call(env, "PUT", "/api/kits/jo-li", kit("Jo B. Li", ["index.html"], true));
  assert.equal(edited.body.kit.hasUnpublishedChanges, true);
  const live = async () => new TextDecoder().decode(await (await env.KITS.get("live/jo-li/index.html")).arrayBuffer());
  assert.equal(await live(), "Jo Li index.html");
  await call(env, "POST", "/api/kits/jo-li/publish", approve);
  assert.equal(await live(), "Jo B. Li index.html");
  assert.ok(!env.KITS.data.has("live/jo-li/logo.png"));
});

test("a live page must come offline before its kit is deleted", async () => {
  const env = setup();
  await call(env, "PUT", "/api/kits/jo-li", kit("Jo Li"));
  await call(env, "PUT", "/api/kits/jo-li-2", kit("Other"));
  await call(env, "POST", "/api/kits/jo-li/publish", approve);
  assert.equal((await call(env, "DELETE", "/api/kits/jo-li")).status, 409);
  await call(env, "POST", "/api/kits/jo-li/unpublish");
  assert.equal((await call(env, "DELETE", "/api/kits/jo-li")).status, 200);
  assert.ok([...env.KITS.data.keys()].every((key) => key.includes("jo-li-2")));
});

test("bad requests are refused", async () => {
  const env = setup();
  assert.equal((await call(env, "PUT", "/api/kits/jo-li", kit("Jo"), {})).status, 403);
  assert.equal((await call(env, "PUT", "/api/kits/jo-li", kit("Jo", ["index.html", "evil.js"]))).status, 400);
  assert.equal((await call(env, "PUT", "/api/kits/Jo%2F..", kit("Jo"))).status, 400);
  assert.equal((await call(env, "GET", "/api/image?url=http://example.com/a.png")).status, 400);
  assert.equal((await call({ ...env, LOCAL_DEV: undefined }, "GET", "/")).status, 403);
  assert.equal((await call({ ...env, LOCAL_DEV: undefined }, "GET", "/api/kits")).status, 403);
});
