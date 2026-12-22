import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

function fakeDB({ fails = false } = {}) {
  const rows = [];
  return {
    rows,
    prepare: () => ({
      bind: (...values) => ({
        run: async () => {
          if (fails) throw new Error("down");
          rows.push(values);
        },
      }),
    }),
  };
}

function submit(fields, DB = fakeDB()) {
  const request = new Request("https://movingboxtracker.com/android/signup", {
    method: "POST",
    body: new URLSearchParams(fields),
  });
  return worker.fetch(request, { DB });
}

test("saves a normalized signup", async () => {
  const DB = fakeDB();
  const response = await submit({ email: " Pat@Example.com ", role: "agent", source: "label", website: "" }, DB);
  assert.equal(response.status, 200);
  assert.match(await response.text(), /on the list/);
  assert.deepEqual(DB.rows[0].slice(0, 3), ["pat@example.com", "agent", "label"]);
});

test("unknown role and source values are not stored as sent", async () => {
  const DB = fakeDB();
  await submit({ email: "pat@example.com", role: "<b>", source: "<b>" }, DB);
  assert.deepEqual(DB.rows[0].slice(1, 3), ["unknown", "direct"]);
});

test("rejects bad addresses and oversized posts", async () => {
  const DB = fakeDB();
  for (const email of ["", "pat", "pat@example", "a b@example.com"]) {
    assert.equal((await submit({ email, role: "moving" }, DB)).status, 400);
  }
  assert.equal((await submit({ email: "a".repeat(5000) }, DB)).status, 413);
  assert.equal(DB.rows.length, 0);
});

test("a filled hidden field is dropped", async () => {
  const DB = fakeDB();
  assert.equal((await submit({ email: "bot@example.com", website: "x" }, DB)).status, 200);
  assert.equal(DB.rows.length, 0);
});

test("a database failure is not reported as success", async () => {
  const response = await submit({ email: "pat@example.com", role: "moving" }, fakeDB({ fails: true }));
  assert.equal(response.status, 500);
  assert.match(await response.text(), /wasn't added/);
});

test("visiting the endpoint goes back to the form, and other posts stay blocked", async () => {
  const visit = await worker.fetch(new Request("https://movingboxtracker.com/android/signup"), {});
  assert.equal(visit.headers.get("Location"), "/android/");
  const post = await worker.fetch(new Request("https://movingboxtracker.com/", { method: "POST" }), {});
  assert.equal(post.status, 405);
});
