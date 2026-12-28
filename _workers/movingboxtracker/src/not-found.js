const AGENT_PATH = /^\/agents\/[^/]+/;

/** Replaces GitHub Pages' 404, which belongs to the blog that hosts these pages. */
export function notFoundPage(request, pathname) {
  // A kit's address may be printed or saved by an agent's clients, so point them at the same sheets.
  const copy = AGENT_PATH.test(pathname)
    ? {
        title: "This moving kit isn't available",
        text: "It may have been taken down, or the address may have a typo. You can still use our free moving checklist and box labels.",
      }
    : {
        title: "We couldn't find that page",
        text: "It may have moved, or the address may have a typo. These might be what you're looking for.",
      };
  return new Response(request.method === "HEAD" ? null : page(copy), {
    status: 404,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      // A kit can be published at this address at any moment.
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex",
    },
  });
}

const page = ({ title, text }) => `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex" />
  <title>${title} | Moving Box Tracker</title>
  <link rel="icon" href="/assets/app/app-icon.png" />
  <script>window.goatcounter = { path: function () { return location.host + "/404" } }</script>
  <script data-goatcounter="https://jefframes.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>
  <style>
    :root { --ink: #161718; --muted: #4f5156; --canvas: #f7f6f3; --surface: #fff; --line: #e5e3de; --warm-deep: #6f3f10; }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 32px 24px;
      color: var(--ink); background: var(--canvas);
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", sans-serif;
      font-size: 17px; line-height: 1.55; -webkit-font-smoothing: antialiased;
    }
    main {
      width: min(480px, 100%); padding: 40px 32px; text-align: center; background: var(--surface);
      border-radius: 32px; box-shadow: 0 24px 70px rgba(30, 27, 22, .10);
    }
    .icon { width: 88px; height: 88px; margin: 0 auto 24px; border-radius: 20px; box-shadow: 0 8px 22px rgba(122, 77, 28, .2); }
    h1 { margin: 0; font-size: 1.9rem; line-height: 1.15; letter-spacing: -.03em; }
    p { margin: 16px 0 0; color: var(--muted); }
    nav { display: grid; gap: 10px; margin-top: 28px; }
    nav a { padding: 13px 18px; border: 1px solid var(--line); border-radius: 14px; color: var(--warm-deep); font-weight: 650; text-decoration: none; }
    nav a:hover { border-color: var(--warm-deep); }
    nav a.primary { border-color: var(--ink); background: var(--ink); color: #fff; }
  </style>
</head>
<body>
  <main>
    <img class="icon" src="/assets/app/app-icon.png" alt="" width="88" height="88" />
    <h1>${title}</h1>
    <p>${text}</p>
    <nav>
      <a class="primary" href="/moving-checklist/">Free moving checklist</a>
      <a href="/printable-moving-labels/">Free box labels</a>
      <a href="/">About Moving Box Tracker</a>
    </nav>
  </main>
</body>
</html>
`;
