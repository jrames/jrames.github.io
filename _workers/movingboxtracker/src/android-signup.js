// Handles the form on /android/. It's a plain form post, so it answers with a full page.

const ROLES = new Set(["moving", "helping", "agent"]);
const SOURCES = new Set(["direct", "home", "label", "agents"]);
const EMAIL = /^[^\s@<>"',;]+@[^\s@<>"',;]+\.[^\s@<>"',;]+$/;
const MAX_BODY_BYTES = 4096;

export async function handleAndroidSignup(request, env) {
  if (request.method !== "POST") {
    return new Response(null, { status: 303, headers: { Location: "/android/" } });
  }

  let form;
  try {
    const body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY_BYTES) return page(413, INVALID);
    form = new URLSearchParams(new TextDecoder().decode(body));
  } catch {
    return page(400, INVALID);
  }

  // Only bots fill in the hidden field. Tell them it worked so they don't retry.
  if (form.get("website")) return page(200, JOINED);

  const email = (form.get("email") ?? "").trim().toLowerCase();
  if (email.length > 254 || !EMAIL.test(email)) return page(400, INVALID);

  const role = ROLES.has(form.get("role")) ? form.get("role") : "unknown";
  const source = SOURCES.has(form.get("source")) ? form.get("source") : "direct";

  try {
    await env.DB.prepare(
      "INSERT OR IGNORE INTO android_signups (email, role, source, ts) VALUES (?, ?, ?, ?)"
    ).bind(email, role, source, Date.now()).run();
  } catch (error) {
    // Never log the address itself.
    console.error("android signup: insert failed", String(error));
    return page(500, FAILED);
  }
  // A repeat signup gets the same page, so the form can't reveal who is on the list.
  return page(200, JOINED);
}

const JOINED = {
  title: "You're on the list",
  body: "If an Android or web version launches, you'll get one email. Until then, the free printables work on any phone.",
  link: ["/#guides", "See the free printables"],
};
const INVALID = {
  title: "Check your email address",
  body: "That address doesn't look complete, so it wasn't saved.",
  link: ["/android/", "Try again"],
};
const FAILED = {
  title: "That didn't save",
  body: "Something went wrong on this end, and your email wasn't added. Please try again in a few minutes.",
  link: ["/android/", "Try again"],
};

function page(status, { title, body, link: [href, label] }) {
  const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex" />
  <title>${title} | Moving Box Tracker</title>
  <link rel="icon" href="/assets/app/app-icon.png" />
  <link rel="stylesheet" href="/assets/css/guide.css" />
  <style>
    main { min-height: 100vh; display: grid; place-items: center; padding: 32px 24px; }
    .card { width: min(460px, 100%); padding: 40px 32px; text-align: center; background: var(--surface); border-radius: 32px; box-shadow: var(--shadow); }
    .card img { width: 72px; height: 72px; margin: 0 auto 24px; border-radius: 16px; }
    .card h1 { font-size: 1.9rem; line-height: 1.1; }
    .card p { margin: 16px 0 24px; color: #4f5155; }
    .card a { color: var(--warm-deep); font-weight: 700; }
  </style>
</head>
<body>
  <main>
    <div class="card">
      <img src="/assets/app/app-icon.png" alt="" />
      <h1>${title}</h1>
      <p>${body}</p>
      <a href="${href}">${label}</a>
    </div>
  </main>
</body>
</html>
`;
  return new Response(html, {
    status,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex" },
  });
}
