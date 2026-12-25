import assert from "node:assert/strict";
import test from "node:test";
import { signedInUser } from "../src/access.js";

const env = { ACCESS_TEAM_DOMAIN: "team.example.com", ACCESS_AUD: "aud-1" };
const algorithm = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]) };
const pair = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
const stranger = await crypto.subtle.generateKey(algorithm, true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1" };
const fetcher = async () => Response.json({ keys: [jwk] });
const now = Math.floor(Date.now() / 1000);
const good = { iss: "https://team.example.com", aud: ["aud-1"], exp: now + 600, email: "admin@example.com" };

async function request(claims, { key = pair.privateKey, header = { alg: "RS256", kid: "k1" } } = {}) {
  const part = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
  const signed = `${part(header)}.${part(claims)}`;
  const signature = Buffer.from(await crypto.subtle.sign(algorithm.name, key, new TextEncoder().encode(signed))).toString("base64url");
  return new Request("https://admin.example.com/", { headers: { "Cf-Access-Jwt-Assertion": `${signed}.${signature}` } });
}

test("a valid Access token signs the admin in", async () => {
  assert.equal(await signedInUser(await request(good), env, fetcher), "admin@example.com");
});

test("everything else is refused", async () => {
  const cases = {
    "no token": new Request("https://admin.example.com/"),
    "not a token": new Request("https://admin.example.com/", { headers: { "Cf-Access-Jwt-Assertion": "a.b.c" } }),
    expired: await request({ ...good, exp: now - 5 }),
    "no expiry": await request({ ...good, exp: undefined }),
    "another application": await request({ ...good, aud: ["aud-2"] }),
    "another team": await request({ ...good, iss: "https://other.example.com" }),
    "wrong signature": await request(good, { key: stranger.privateKey }),
    "unknown key": await request(good, { header: { alg: "RS256", kid: "k2" } }),
    "no algorithm": await request(good, { header: { alg: "none", kid: "k1" } }),
  };
  for (const [name, value] of Object.entries(cases)) assert.equal(await signedInUser(value, env, fetcher), null, name);
});

test("nobody gets in before Access is configured", async () => {
  assert.equal(await signedInUser(await request(good), { ACCESS_TEAM_DOMAIN: "", ACCESS_AUD: "" }, fetcher), null);
});
