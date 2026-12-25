// Verifies the token Cloudflare Access adds to each request, so the admin stays closed even
// if the Access application is misconfigured or a route is added around it.

let cachedKeys = { domain: "", expires: 0, keys: [] };

const decode = (part) => Uint8Array.from(atob(part.replace(/-/g, "+").replace(/_/g, "/")), (ch) => ch.charCodeAt(0));
const decodeJSON = (part) => JSON.parse(new TextDecoder().decode(decode(part)));

async function signingKeys(domain, fetcher) {
  if (cachedKeys.domain === domain && cachedKeys.expires > Date.now()) return cachedKeys.keys;
  const response = await fetcher(`https://${domain}/cdn-cgi/access/certs`);
  if (!response.ok) throw new Error("Could not load Access keys");
  const { keys } = await response.json();
  cachedKeys = { domain, expires: Date.now() + 60 * 60 * 1000, keys };
  return keys;
}

/** Returns the signed-in email, or null when the request must be refused. */
export async function signedInUser(request, env, fetcher = fetch) {
  // Set only by `npm run dev`; it is not in wrangler.jsonc, so a deploy never has it.
  if (env.LOCAL_DEV === "1" || env.LOCAL_DEV === 1) return "local";
  const { ACCESS_TEAM_DOMAIN: domain, ACCESS_AUD: audience } = env;
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!domain || !audience || !token) return null;
  try {
    const [header, payload, signature] = token.split(".");
    const { alg, kid } = decodeJSON(header);
    if (alg !== "RS256") return null;
    const jwk = (await signingKeys(domain, fetcher)).find((key) => key.kid === kid);
    if (!jwk) return null;
    const algorithm = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
    const key = await crypto.subtle.importKey("jwk", jwk, algorithm, false, ["verify"]);
    const signed = new TextEncoder().encode(`${header}.${payload}`);
    if (!(await crypto.subtle.verify(algorithm, key, decode(signature), signed))) return null;
    const claims = decodeJSON(payload);
    const now = Date.now() / 1000;
    if (claims.iss !== `https://${domain}` || ![claims.aud].flat().includes(audience)) return null;
    if (!(claims.exp > now) || (claims.nbf && claims.nbf > now + 60)) return null;
    return claims.email || null;
  } catch {
    return null;
  }
}
