import { signedInUser } from "./access.js";

// R2 layout: kits/<slug>.json is the record; drafts/<slug>/* is what the admin previews;
// live/<slug>/* is what movingboxtracker.com/agents/<slug>/ serves.
const LIVE_URL = "https://movingboxtracker.com/agents/";
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const FILE = /^(?:index\.html|headshot\.jpg|logo\.png|(?:moving|pcs)-[a-z0-9-]+\.(?:pdf|jpg))$/;
const TYPES = { html: "text/html; charset=utf-8", jpg: "image/jpeg", png: "image/png", pdf: "application/pdf" };
const MAX_KIT_BYTES = 40 * 1024 * 1024;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

const typeOf = (name) => TYPES[name.split(".").pop()];
const json = (body, status = 200) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });
const fail = (status, error) => json({ error }, status);

export default {
  async fetch(request, env) {
    const user = await signedInUser(request, env);
    if (!user) return new Response("Sign in required", { status: 403 });

    const url = new URL(request.url);
    // The page always sends this header. Other sites can't without a CORS preflight, which
    // fails, so nobody can publish by getting a signed-in admin to open a link.
    if (!["GET", "HEAD"].includes(request.method) && request.headers.get("X-Kit-Admin") !== "1") {
      return fail(403, "Missing admin header");
    }

    const [area, ...rest] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);
    if (area === "preview") return preview(env, rest, url);
    if (area === "api") return api(request, env, rest, url, user);
    return env.ASSETS.fetch(request);
  },
};

async function preview(env, [slug, file = "index.html"], url) {
  if (!SLUG.test(slug || "") || !FILE.test(file)) return new Response("Not found", { status: 404 });
  if (url.pathname === `/preview/${slug}`) return Response.redirect(`${url.origin}/preview/${slug}/`, 302);
  const object = await env.KITS.get(`drafts/${slug}/${file}`);
  if (!object) return new Response("Not found", { status: 404 });
  return new Response(object.body, { headers: { "Content-Type": typeOf(file), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" } });
}

async function api(request, env, [resource, slug, action], url, user) {
  const route = `${request.method} ${resource}`;
  if (route === "GET image") return fetchImage(url.searchParams.get("url"));
  if (resource !== "kits") return fail(404, "Not found");
  if (route === "GET kits" && !slug) return json({ kits: await listKits(env) });
  if (!SLUG.test(slug || "") || slug.length > 60) return fail(400, "Use letters, numbers, and hyphens in the page address.");

  const record = await readRecord(env, slug);
  if (request.method === "PUT" && !action) return saveDraft(request, env, slug, record, user);
  if (!record) return fail(404, "That kit doesn't exist.");
  if (request.method === "POST" && action === "publish") return publish(request, env, record, user);
  if (request.method === "POST" && action === "unpublish") return unpublish(env, record);
  if (request.method === "DELETE" && !action) return remove(env, record);
  return fail(404, "Not found");
}

async function readRecord(env, slug) {
  const object = await env.KITS.get(`kits/${slug}.json`);
  return object ? object.json() : null;
}

const writeRecord = (env, record) =>
  env.KITS.put(`kits/${record.slug}.json`, JSON.stringify(record), { httpMetadata: { contentType: "application/json" } });

async function keysUnder(env, prefix) {
  const keys = [];
  let cursor;
  do {
    const page = await env.KITS.list({ prefix, cursor });
    keys.push(...page.objects.map((object) => object.key));
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  return keys;
}

async function listKits(env) {
  const keys = await keysUnder(env, "kits/");
  const records = await Promise.all(keys.map(async (key) => (await env.KITS.get(key))?.json()));
  return records.filter(Boolean).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

/** Replace everything under a prefix, writing new files before removing ones no longer used. */
async function replaceFiles(env, prefix, files) {
  const old = await keysUnder(env, prefix);
  await Promise.all(files.map(([name, body]) => env.KITS.put(prefix + name, body, { httpMetadata: { contentType: typeOf(name) } })));
  const current = new Set(files.map(([name]) => prefix + name));
  const stale = old.filter((key) => !current.has(key));
  if (stale.length) await env.KITS.delete(stale);
}

async function saveDraft(request, env, slug, record, user) {
  if (Number(request.headers.get("Content-Length")) > MAX_KIT_BYTES) return fail(413, "That kit is too large.");
  const form = await request.formData();
  // Two agents can share a name; never replace one's kit while making the other's.
  if (record && form.get("replace") !== "1") {
    return fail(409, `The address "${slug}" is already used by ${record.config.name}. Choose another, or open that kit to edit it.`);
  }
  const config = JSON.parse(form.get("config"));
  const files = form.getAll("files");
  if (!files.some((file) => file.name === "index.html") || files.some((file) => !FILE.test(file.name))) {
    return fail(400, "The kit is missing files. Try creating it again.");
  }
  await replaceFiles(env, `drafts/${slug}/`, await Promise.all(files.map(async (file) => [file.name, await file.arrayBuffer()])));
  const now = new Date().toISOString();
  const saved = {
    ...record, slug, config,
    createdAt: record?.createdAt ?? now, updatedAt: now, updatedBy: user,
    hasUnpublishedChanges: true,
    files: files.map((file) => file.name),
  };
  await writeRecord(env, saved);
  return json({ kit: saved });
}

async function publish(request, env, record, user) {
  const { approved } = await request.json().catch(() => ({}));
  if (approved !== true) return fail(400, "Confirm that the agent approved this kit before publishing.");
  const files = await Promise.all(record.files.map(async (name) => {
    const object = await env.KITS.get(`drafts/${record.slug}/${name}`);
    return object && [name, await object.arrayBuffer()];
  }));
  if (files.some((file) => !file)) return fail(409, "Part of this draft is missing. Create it again before publishing.");
  await replaceFiles(env, `live/${record.slug}/`, files);
  const kit = {
    ...record, hasUnpublishedChanges: false,
    publishedAt: new Date().toISOString(), publishedBy: user, liveUrl: `${LIVE_URL}${record.slug}/`,
  };
  await writeRecord(env, kit);
  return json({ kit });
}

async function unpublish(env, record) {
  const live = await keysUnder(env, `live/${record.slug}/`);
  if (live.length) await env.KITS.delete(live);
  const { publishedAt, publishedBy, liveUrl, ...kit } = record;
  kit.hasUnpublishedChanges = true;
  await writeRecord(env, kit);
  return json({ kit });
}

async function remove(env, record) {
  if (record.publishedAt) return fail(409, "Take the page offline before deleting it.");
  await env.KITS.delete([...(await keysUnder(env, `drafts/${record.slug}/`)), `kits/${record.slug}.json`]);
  return json({ deleted: true });
}

/** Browsers can't read most images from other sites, so image links are fetched here. */
async function fetchImage(address) {
  let target;
  try {
    target = new URL(address);
  } catch {
    return fail(400, "That image link isn't a full web address.");
  }
  if (target.protocol !== "https:") return fail(400, "Image links need to start with https://");
  const response = await fetch(target, { headers: { Accept: "image/*" }, signal: AbortSignal.timeout(10000) }).catch(() => null);
  const type = response?.headers.get("Content-Type") || "";
  if (!response?.ok || !type.startsWith("image/")) return fail(422, "That link didn't return an image. Save the image and upload it instead.");
  if (Number(response.headers.get("Content-Length")) > MAX_IMAGE_BYTES) return fail(413, "That image is over 10 MB.");
  const body = await response.arrayBuffer();
  if (body.byteLength > MAX_IMAGE_BYTES) return fail(413, "That image is over 10 MB.");
  // An SVG opened directly could run scripts on this origin; the sandbox stops that.
  return new Response(body, { headers: { "Content-Type": type, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'" } });
}
