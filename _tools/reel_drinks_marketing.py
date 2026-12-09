"""The launch pages of the Reel Drinks site: home page sections, support/FAQ and press kit.

Imported by reel_drinks_pages.py, which wraps these bodies in the shared page chrome. Settings (App Store
URL, price, support email, screenshots) come from the top of _tools/reel-drinks/films.json. Pricing copy
follows the app repo's docs/business.md: in-stock films are free, a special order uses the one free
rental or a one-time Lifetime Membership, and there is no subscription.
"""

import html

e = html.escape

BASE = "/reel-drinks"  # Where the pages sit in this repo (www.jefframes.com/reel-drinks/).
# Where they are canonical: films.json's `canonicalURL`, set by the generator. reeldrinks.xyz serves the
# same files through _workers/reeldrinks-site, and written links are relative so both hosts work.
CANONICAL_ROOT = "https://reeldrinks.xyz"


def absolute(path):
    """The canonical URL of a site path written as /reel-drinks/...: https://reeldrinks.xyz/support/."""
    assert path.startswith(BASE), path
    return CANONICAL_ROOT.rstrip("/") + path[len(BASE):]
PROVIDER_TOKEN = "119038783"  # App Store Connect provider token; Apple ignores `ct` without `pt`.
APP_STORE_TITLE = "Reel Drinks: Movie Cocktails"
TAGLINE = "Real cocktails for the movie you're watching tonight."
SHORT_DESCRIPTION = ("Reel Drinks pairs any movie with real cocktails. Pick a film and get a lineup of established "
                     "recipes matched to its mood, era, setting and colors, each with a name and a note on why it fits. "
                     "Then check your own bottles: what you can make tonight, and the one bottle that unlocks the most.")
APPLE_LOGO = ('<svg viewBox="0 0 384 512" aria-hidden="true"><path d="M318.7 268.7c-.2-36.7 16.4-64.4 50-84.8-18.8-26.9-47.2-41.7-84.7-44.6'
              '-35.5-2.8-74.3 20.7-88.5 20.7-15 0-49.4-19.7-76.4-19.7C63.3 141.2 4 184.8 4 273.5q0 39.3 14.4 81.2c12.8 36.7 59 126.7 107.2 125.2'
              ' 25.2-.6 43-17.9 75.8-17.9 31.8 0 48.3 17.9 76.4 17.9 48.6-.7 90.4-82.5 102.6-119.3-65.2-30.7-61.7-90-61.7-91.9zm-56.6-164.2'
              'c27.3-32.4 24.8-61.9 24-72.5-24.1 1.4-52 16.4-67.9 34.9-17.5 19.8-27.8 44.3-25.6 71.9 26.1 2 49.9-11.4 69.5-34.3z"/></svg>')

FEATURES = [
    ("Certified real", "Real recipes, never invented",
     "Every drink comes from a catalog of over 500 established cocktails: IBA specs, bar publications and classic "
     "bar books. The AI picks and names drinks from that catalog; it never makes one up."),
    ("Your bottles", "Built around your Back Bar",
     "Tell Reel Drinks which bottles you own, or scan your shelf with the camera. Every lineup shows what you can make tonight."),
    ("One bottle away", "The bottle worth buying",
     "When a drink is one ingredient short, the app says so, and names the single bottle that would unlock the most drinks."),
    ("Bonus feature", "Director's Cut",
     "Some drinks come with a variation made for that film. Tap it and the whole recipe switches."),
    ("As seen on screen", "The film's own drinks",
     "When a movie has a famous drink of its own, it leads the lineup."),
    ("Party size", "Mixing for a crowd",
     "Scale any recipe from 1 to 24 glasses, with totals for the whole batch."),
]


# Store links

def store_url(site, campaign):
    url = site["appStoreURL"]
    return f"{url}{'&' if '?' in url else '?'}pt={PROVIDER_TOKEN}&ct={campaign}"


def store_buttons(site, page, placement):
    """The App Store badge once `appStoreURL` is set; until then a placeholder badge plus the TestFlight button.

    The badge is drawn in CSS like Trip Tunes'; swap in Apple's official badge artwork before launch.
    GoatCounter click names are reel-drinks-<target>-<page>-<placement>."""
    if site.get("appStoreURL"):
        return (f'<a class="appstore" href="{e(store_url(site, f"web-{page}"))}" '
                f'data-goatcounter-click="reel-drinks-app-store-{page}-{placement}">'
                f'{APPLE_LOGO}<span><small>Download on the</small><strong>App Store</strong></span></a>')
    badge = (f'<span class="appstore soon" title="The App Store link goes here at launch">{APPLE_LOGO}'
             f'<span><small>Coming soon to the</small><strong>App Store</strong></span></span>')
    beta = ""
    if site.get("betaURL"):
        beta = (f'<a class="button" href="{e(site["betaURL"])}" '
                f'data-goatcounter-click="reel-drinks-beta-{page}-{placement}">Join the iPhone beta</a>')
    return badge + beta


# Home page

def features_section():
    cards = "".join(f"""
      <div class="feature">
        <span class="sticker">{e(sticker)}</span>
        <h3>{e(title)}</h3>
        <p>{e(text)}</p>
      </div>""" for sticker, title, text in FEATURES)
    return f"""    <section id="features" class="section">
      <p class="eyebrow">Now playing</p>
      <h2 class="section-head">A drinks menu for every film</h2>
      <div class="features">{cards}
      </div>
      <p class="also"><strong>Also in the box:</strong> My Tapes, for saving pairings and rating the drink and the movie
      (five stars each, plus notes) · share links for any drink · iCloud sync across your devices · no account, no sign-in.</p>
    </section>"""


def screenshot_figure(shot, full_size_link=False):
    if "placeholder" in shot:
        return f"""        <figure class="shot placeholder">
          <div class="phone"><span>Screenshot to come</span></div>
          <figcaption>{e(shot['placeholder'])}</figcaption>
        </figure>"""
    src = f"{BASE}/assets/screenshots/{e(shot['file'])}"
    image = f'<img src="{src}" alt="{e(shot["alt"])}" loading="lazy" />'
    if full_size_link:
        image = f'<a href="{src}" download>{image}</a>'
    return f"""        <figure class="shot">
          <div class="phone">{image}</div>
          <figcaption>{e(shot['caption'])}</figcaption>
        </figure>"""


def screenshots_section(site):
    figures = "\n".join(screenshot_figure(s) for s in site.get("screenshots", []))
    return f"""    <section id="screenshots" class="section">
      <p class="eyebrow">Coming attractions</p>
      <h2 class="section-head">Inside the store</h2>
      <div class="shots">
{figures}
      </div>
    </section>"""


def pricing_section(site):
    price = e(site.get("price", ""))
    return f"""    <section id="pricing" class="section">
      <p class="eyebrow">Rental rates</p>
      <h2 class="section-head">Free to browse. Pay once if you want more.</h2>
      <p class="section-lede">Every film in Reel Drinks is either <strong class="in-stock">in stock</strong> or a
      <strong class="special">special order</strong>, and the app shows which before you tap.</p>
      <div class="rates">
        <div class="rate">
          <span class="sticker cyan">In stock</span>
          <h3>Free</h3>
          <p>Any film someone has already paired opens in a moment, free for everyone.</p>
          <ul>
            <li>Every in-stock film and its full lineup</li>
            <li>Back Bar, recipes, scaling, My Tapes and sharing</li>
            <li>One free special order, on the house</li>
          </ul>
        </div>
        <div class="rate member">
          <span class="sticker yellow">Special order</span>
          <h3>Lifetime Membership <span class="price">{price} once</span></h3>
          <p>Pair any film nobody has paired yet, whenever you like.</p>
          <ul>
            <li>Special orders for any film</li>
            <li>One purchase. No subscription, ever.</li>
            <li>Restore it on a new iPhone</li>
          </ul>
        </div>
      </div>
      <p class="fine">A special order is the one time a film's lineup is made. After that, the film is in stock for
      everyone. If a special order doesn't finish, it doesn't use your free rental.</p>
    </section>"""


def home_body(site, cards, list_links):
    return f"""  <main class="shell wide">
    <header class="hero landing">
      <img class="hero-icon" src="{BASE}/assets/app-icon.png" alt="Reel Drinks app icon" />
      <p class="eyebrow">Now showing on iPhone</p>
      <h1>{e(TAGLINE)}</h1>
      <p class="lede">Pick a film and Reel Drinks pours a lineup of drinks that suit its mood, era, setting and colors.
      Every one is an established recipe, never an invented one. Then it checks your bottles.</p>
      <div class="actions">{store_buttons(site, "home", "hero")}</div>
      <p class="fine center">Free to download, with an optional one-time membership. For adults of legal drinking age.</p>
    </header>
    <section class="how">
      <div><span class="num">01</span><h3>Pick a film</h3><p>Search any movie, or browse New Releases and the films you've rented lately.</p></div>
      <div><span class="num">02</span><h3>Get the lineup</h3><p>Drinks matched to the film, each with a name and a note on why it fits.</p></div>
      <div><span class="num">03</span><h3>Check your bar</h3><p>See what you can make tonight and the one bottle that unlocks the most.</p></div>
    </section>
{features_section()}
{screenshots_section(site)}
{pricing_section(site)}
    <section id="pairings" class="section">
      <p class="eyebrow">Staff picks</p>
      <h2 class="section-head">Tonight's pairings</h2>
      <section class="grid">
{cards}
      </section>
      <div class="actions left">{list_links}</div>
    </section>
    <section class="cta">
      <h2>What are you watching tonight?</h2>
      <p>Pair it with something real. Questions first? The <a href="{BASE}/support/">help desk</a> has answers.</p>
      <div class="actions">{store_buttons(site, "home", "footer")}</div>
    </section>
  </main>"""


def home_ld(site):
    app = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Reel Drinks",
           "alternateName": APP_STORE_TITLE, "description": SHORT_DESCRIPTION, "operatingSystem": "iOS",
           "applicationCategory": "LifestyleApplication", "image": absolute(f"{BASE}/assets/press/reel-drinks-icon-1024.png"), "url": absolute(f"{BASE}/"),
           "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}
    if site.get("appStoreURL"):
        app["downloadUrl"] = site["appStoreURL"]
    return app


# Support

FAQ = [
    ("Pairings", [
        ("How does Reel Drinks choose drinks for a film?",
         "It reads the film's genres, plot, era, setting and colors, scores every recipe in the catalog against them, and "
         "has an AI pick and name the best fits. The AI only chooses from the catalog; it can't add a drink or change a recipe."),
        ("Are the recipes real?",
         "Yes. Every recipe is an established drink from IBA specs, bar publications or classic bar books, written up in our "
         "own words and checked for balance. The About screen (the info button on the Rent tab) lists the sources."),
        ("Why does a new film take a few seconds?",
         "A film nobody has paired yet is a special order: its lineup is made the first time anyone opens it, which takes "
         "10 to 20 seconds. Spin the tape while you wait. After that it's in stock and opens in a moment for everyone."),
        ("A friend got the same drinks in a different order. Why?",
         "The app shuffles the lower part of a lineup so that you don't see the same drinks film after film. The top two "
         "picks stay put."),
        ("Can I get non-alcoholic drinks?",
         "Reel Drinks is a cocktail app, so lineups are almost always alcoholic. A zero-proof drink appears only now and then."),
        ("I can't find a film.",
         "Try the original title or add the year. Search covers films listed on Wikidata, so very new or very obscure "
         "films can be missing for a while."),
        ("A pairing doesn't fit the film, or has a mistake.",
         "Please tell us: email the film and the drink name, and we'll fix it for everyone."),
    ]),
    ("Pricing and purchases", [
        ("What's the difference between in stock and a special order?",
         "A film someone has already paired is in stock: it's free and opens right away. A film nobody has paired yet is a "
         "special order. Search shows a sticker on every film, so you know which is which before you tap."),
        ("What do I get for free?",
         "Every in-stock film, plus the Back Bar, every recipe, scaling, My Tapes and sharing. You also get one free special order."),
        ("What does Lifetime Membership include?",
         "Special orders for any film, whenever you like, for a single one-time purchase. There's no subscription."),
        ("Does a special order that fails use my free rental?",
         "No. A rental is used only when a special order comes back with a full lineup."),
        ("How do I restore my membership on a new iPhone?",
         "Sign in with the same Apple Account, open the membership card on the Rent tab and tap Restore Purchases."),
        ("How do I get a refund?",
         "Purchases go through Apple, so refunds do too: request one at reportaproblem.apple.com."),
    ]),
    ("Back Bar", [
        ("How do I add my bottles?",
         "On the Back Bar tab, search for each bottle type, or use Scan Your Bar to add them from photos of your shelf. "
         "Stock a Starter Bar in the ••• menu adds the common basics in one tap."),
        ("Do I need the exact brand?",
         "No. Matching works by type (London dry gin, bourbon, sweet vermouth), so any brand counts. You can add a brand "
         "as a note for yourself."),
        ("What happens to the photos when I scan my bar?",
         "They're resized, stripped of location and other metadata, sent to identify the bottles, and then thrown away. "
         "They aren't stored. The privacy policy has the details."),
    ]),
    ("Your data", [
        ("Do I need an account?",
         "No. There's no sign-up and no sign-in."),
        ("Does my bar sync between devices?",
         "Yes. Your Back Bar and My Tapes sync through your own iCloud account when you're signed in to iCloud."),
        ("What do you collect?",
         "Anonymous usage counts and the film searches needed to find drinks; never your bar, your notes or your name. "
         "Read the privacy policy for everything."),
    ]),
    ("Requirements", [
        ("Which devices does Reel Drinks run on?",
         "iPhone, with iOS 26.2 or later."),
        ("Who is Reel Drinks for?",
         "Adults of legal drinking age. Reel Drinks shows recipes only; it doesn't sell or deliver alcohol. "
         "Please drink responsibly."),
    ]),
]


def support_body(site):
    email = e(site.get("supportEmail", ""))
    groups = []
    for group, items in FAQ:
        entries = "".join(f"""
        <details class="faq">
          <summary>{e(question)}</summary>
          <p>{e(answer)}</p>
        </details>""" for question, answer in items)
        groups.append(f"""      <section class="faq-group">
        <h2>{e(group)}</h2>{entries}
      </section>""")
    return f"""  <main class="shell">
    <header class="hero">
      <p class="eyebrow">Customer service desk</p>
      <h1>Help &amp; FAQ</h1>
      <p class="lede">Answers to the usual questions about pairings, pricing and your Back Bar. Still stuck? Write to us and a person will reply.</p>
    </header>
    <section class="contact-card">
      <div>
        <h2>Contact support</h2>
        <p>Email <a href="mailto:{email}?subject=Reel%20Drinks%20support">{email}</a>. Include your iPhone model, your iOS
        version and, for a pairing problem, the film and the drink.</p>
        <p class="fine">Beta testers: take a screenshot in the app and tap Share Beta Feedback, or use the TestFlight app.</p>
      </div>
      <a class="button" href="mailto:{email}?subject=Reel%20Drinks%20support" data-goatcounter-click="reel-drinks-support-email">Email support</a>
    </section>
{chr(10).join(groups)}
    <section class="cta">
      <h2>Not a member yet?</h2>
      <p>Reel Drinks is free to download; every in-stock film is free.</p>
      <div class="actions">{store_buttons(site, "support", "footer")}</div>
    </section>
  </main>"""


def support_ld():
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                           for _, items in FAQ for q, a in items]}


# Press kit

def press_body(site):
    email = e(site.get("supportEmail", ""))
    price = e(site.get("price", ""))
    store = (f'<a href="{e(site["appStoreURL"])}">{e(site["appStoreURL"])}</a>' if site.get("appStoreURL")
             else '<span class="pending">Link at launch</span>')
    shots = "\n".join(screenshot_figure(s, full_size_link=True) for s in site.get("screenshots", []))
    features = "".join(f"<li><strong>{e(title)}.</strong> {e(text)}</li>" for _, title, text in FEATURES)
    return f"""  <main class="shell">
    <header class="hero">
      <p class="eyebrow">Press kit</p>
      <h1>Reel Drinks</h1>
      <p class="lede">{e(TAGLINE)} Everything you need to write about the app: descriptions, screenshots, the icon and how to reach us.</p>
    </header>

    <section class="press">
      <h2>At a glance</h2>
      <dl class="facts">
        <dt>App name</dt><dd>Reel Drinks</dd>
        <dt>App Store title</dt><dd>{e(APP_STORE_TITLE)}</dd>
        <dt>Tagline</dt><dd>{e(TAGLINE)}</dd>
        <dt>Platform</dt><dd>iPhone, iOS 26.2 or later</dd>
        <dt>Price</dt><dd>Free download. Lifetime Membership is an optional {price} one-time purchase. No subscription.</dd>
        <dt>Release</dt><dd><span class="pending">Launch date to come</span>; public beta on TestFlight now</dd>
        <dt>App Store</dt><dd>{store}</dd>
        <dt>Developer</dt><dd>Jeff Rames, independent</dd>
        <dt>Audience</dt><dd>Adults of legal drinking age</dd>
      </dl>
    </section>

    <section class="press">
      <h2>Short description</h2>
      <p>{e(SHORT_DESCRIPTION)}</p>
    </section>

    <section class="press">
      <h2>About Reel Drinks</h2>
      <p>Reel Drinks is a movie-night cocktail app styled like a late-80s video rental store. Search for any film, or
      browse New Releases, and the app pours a lineup of drinks that suit it: a cool blue Martini for a neon-lit future,
      a warm mulled cup for a snowed-in Christmas classic. Each drink gets a name and a short note on why it fits.</p>
      <p>The name is a pun, and a promise: these are real drinks. Many AI drink apps invent recipes. Every Reel Drinks
      recipe comes from a curated catalog of more than 500 established cocktails, drawn from IBA specifications, bar
      publications and public-domain bar books. The AI only picks and names drinks from that catalog.</p>
      <p>Reel Drinks also knows your bar. Add your bottles by hand or by scanning your shelf, and every lineup shows what
      you can make tonight, what's one bottle away, and which single bottle would unlock the most drinks.</p>
    </section>

    <section class="press">
      <h2>Key features</h2>
      <ul class="feature-list">{features}
        <li><strong>My Tapes.</strong> Save pairings, rate the drink and the movie, add notes, and sync through iCloud.</li>
      </ul>
    </section>

    <section class="press">
      <h2>Screenshots</h2>
      <p class="fine">Click a screenshot for the full-size file. These are from a beta build; final App Store screenshots are coming.</p>
      <div class="shots">
{shots}
      </div>
    </section>

    <section class="press">
      <h2>App icon</h2>
      <div class="icons">
        <a href="{BASE}/assets/press/reel-drinks-icon-1024.png" download><img src="{BASE}/assets/press/reel-drinks-icon-1024.png" alt="Reel Drinks app icon" /><span>Default · 1024 × 1024 PNG</span></a>
        <a href="{BASE}/assets/press/reel-drinks-icon-1024-dark.png" download><img src="{BASE}/assets/press/reel-drinks-icon-1024-dark.png" alt="Reel Drinks app icon, dark appearance" /><span>Dark · 1024 × 1024 PNG</span></a>
      </div>
    </section>

    <section class="press">
      <h2>Good to know</h2>
      <ul class="feature-list">
        <li>Reel Drinks shows recipes only. It doesn't sell, deliver or advertise alcohol.</li>
        <li>The app uses no film poster art. Its VHS cases are drawn in code from each film's title and year.</li>
        <li>Movie details come from Wikidata and Wikipedia; New Releases come from Apple's public top-movies chart.</li>
      </ul>
    </section>

    <section class="press">
      <h2>About the developer</h2>
      <p>Reel Drinks is made by Jeff Rames, an independent iOS developer who also makes
      <a href="https://triptunes.xyz">Trip Tunes</a>, the road-trip playlist app, and
      <a href="https://movingboxtracker.com">Moving Box Tracker</a>.</p>
    </section>

    <section class="press">
      <h2>Contact</h2>
      <dl class="facts">
        <dt>Press and support</dt><dd><a href="mailto:{email}?subject=Reel%20Drinks%20press">{email}</a></dd>
        <dt>Website</dt><dd><a href="{BASE}/">{e(absolute(f"{BASE}/").removeprefix("https://"))}</a></dd>
      </dl>
    </section>
  </main>"""
