#!/usr/bin/env python3
"""Builds the Reel Drinks site under reel-drinks/: the launch home page, support, press kit and the pairing pages.

    python3 _tools/reel_drinks_pages.py            # build from cached answers, fetching any missing
    python3 _tools/reel_drinks_pages.py --refresh  # re-fetch every answer first

Films, lists, the beta and App Store links and the screenshots live in _tools/reel-drinks/films.json;
the home, support and press-kit content is in reel_drinks_marketing.py. Answers come from the drinks
Worker's free `GET /v1/films/{id}/answer` and are cached in _tools/reel-drinks/answers/ so builds are
repeatable. The script never generates an answer (that's a paid model call): pair a new film in the
app first. Recipes come from the app's bundled catalog (../ReelDrinks/ReelDrinks/Resources/catalog.json).
"""

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import reel_drinks_marketing as marketing
from reel_drinks_marketing import BASE, absolute, store_buttons

SITE = Path(__file__).resolve().parent.parent
DATA = SITE / "_tools" / "reel-drinks"
OUT = SITE / "reel-drinks"
DEFAULT_CATALOG = SITE.parent / "ReelDrinks" / "ReelDrinks" / "Resources" / "catalog.json"
DRINKS_URL = "https://reeldrinks-drinks.jrames.workers.dev"
LINEUP_SIZE = 5
FRACTIONS = [(0, ""), (0.25, "¼"), (1 / 3, "⅓"), (0.5, "½"), (2 / 3, "⅔"), (0.75, "¾"), (1, "")]
CITRUS = {"lime", "lemon", "orange", "grapefruit"}

e = html.escape


# Data

def slugify(text):
    text = text.lower().replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def fetch_answer(film_id, catalog_version):
    url = f"{DRINKS_URL}/v1/films/{film_id}/answer?catalog={catalog_version}"
    request = urllib.request.Request(url, headers={"User-Agent": "reel-drinks-pages"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def load_answers(films, catalog_version, refresh):
    cache = DATA / "answers"
    cache.mkdir(parents=True, exist_ok=True)
    answers = {}
    for film in films:
        path = cache / f"{film['id']}.json"
        if path.exists() and not refresh:
            answers[film["id"]] = json.loads(path.read_text())
            continue
        answer = fetch_answer(film["id"], catalog_version)
        if answer is None or not answer.get("complete"):
            print(f"skip {film['title']}: no complete stored answer (pair it in the app first)", file=sys.stderr)
            continue
        path.write_text(json.dumps(answer, indent=1, ensure_ascii=False) + "\n")
        answers[film["id"]] = answer
    return answers


def lineup(answer, recipes, edit):
    """Select only stored pairings. Rank before truncation so lower picks can be featured."""
    promoted = edit.get("promote", [])
    touches = {t["recipe"]: t for t in answer.get("touches", [])}
    cuts = {cut["classic"]: cut for cut in answer.get("cuts", [])}
    drinks, seen = [], set()
    for signature in answer.get("signatures", []):
        if signature["id"] in recipes and signature["id"] not in seen:
            seen.add(signature["id"])
            drinks.append({"recipe": recipes[signature["id"]], "name": signature["name"],
                           "blurb": signature.get("sceneNote") or "", "signature": signature})
    for pick in answer.get("picks", []):
        if pick["id"] in recipes and pick["id"] not in seen:
            seen.add(pick["id"])
            drinks.append({"recipe": recipes[pick["id"]], "name": pick["name"], "blurb": pick["blurb"]})
    # The app leads with on-screen drinks, but a straight pour (a glass of brandy) is a weak opener for a page
    # meant to sell the app, so the site leads with a cocktail and shows the pour right after it.
    pours = [d for d in drinks if d.get("signature") and d["recipe"].get("signatureOnly")]
    rest = [d for d in drinks if d not in pours]
    if pours and rest:
        drinks = rest[:1] + pours + rest[1:]
    if missing := set(promoted) - seen:
        raise ValueError(f"Missing editorial picks: {missing}")
    rank = {key: i for i, key in enumerate(promoted)}
    drinks.sort(key=lambda d: rank.get(d["recipe"]["id"], len(rank)))
    drinks = drinks[:LINEUP_SIZE]
    seen = {d["recipe"]["id"] for d in drinks}
    for drink in drinks:
        key = drink["recipe"]["id"]
        drink.update(edit.get("copy", {}).get(key, {}))
        if key in touches:
            drink["touch"] = touches[key]
        cut = cuts.get(drink["recipe"]["id"])
        if cut and cut["recipe"] in recipes and not any(d in seen for d in cut.get("duplicates", [])):
            drink["cut"] = {**cut, **edit.get("cutCopy", {}).get(key, {}), "recipeData": recipes[cut["recipe"]]}
    return drinks


# Formatting (mirrors Model/Formatting.swift in the app)

def fraction(value):
    whole = int(value // 1)
    nearest = min(FRACTIONS, key=lambda option: abs(option[0] - (value - whole)))
    if nearest[0] == 1:
        return str(whole + 1)
    if whole == 0:
        return nearest[1] or "0"
    return f"{whole}{nearest[1]}"


def measure(ingredient):
    unit, amount = ingredient["unit"], ingredient.get("amount")
    if unit == "top":
        return "Top"
    if unit == "rinse":
        return "Rinse"
    if unit == "pinch":
        return f"{fraction(amount)} pinch" if amount else "Pinch"
    if amount is None:
        return ""
    number, plural = fraction(amount), amount > 1
    if unit == "slice" and ingredient["categoryID"] in CITRUS:
        return f"{number} {'wedges' if plural else 'wedge'}"
    words = {"oz": "oz", "barspoon": "barspoon", "tsp": "tsp", "leaves": "leaves",
             "dash": "dashes" if plural else "dash", "drop": "drops" if plural else "drop",
             "slice": "slices" if plural else "slice", "sprig": "sprigs" if plural else "sprig"}
    return f"{number} {words[unit]}" if unit in words else number


def ingredient_name(ingredient, categories):
    """"¾ oz Lime juice" but "4 wedges Limes" (RecipeIngredient.displayName in the app)."""
    category = categories.get(ingredient["categoryID"], {})
    name = category.get("name", ingredient["categoryID"])
    if ingredient["unit"] in {"oz", "tsp", "barspoon", "dash", "drop"}:
        name = category.get("measuredName") or name
    if ingredient.get("note"):
        name += f" ({ingredient['note']})"
    if ingredient.get("isOptional"):
        name += ", optional"
    return name


def glass_label(glass):
    """"Cocktail" → "Cocktail glass"; names that already say what they are ("Tiki mug", "Julep cup") stay."""
    if not glass:
        return ""
    if re.search(r"(glass|mug|cup|flute|balloon)$", glass, re.IGNORECASE):
        return glass
    return f"{glass} glass"


# Pages

def page(title, description, path, body, json_ld=None, image="assets/app-icon.png"):
    canonical = absolute(path)
    ld = f'\n  <script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>' if json_ld else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{e(title)}</title>
  <meta name="description" content="{e(description)}" />
  <link rel="canonical" href="{canonical}" />
  <link rel="icon" href="{BASE}/assets/app-icon.png" />
  <link rel="stylesheet" href="{BASE}/assets/site.css" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Reel Drinks" />
  <meta property="og:title" content="{e(title)}" />
  <meta property="og:description" content="{e(description)}" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:image" content="{absolute(f'{BASE}/{image}')}" />
  <meta name="twitter:card" content="summary" />
  <script>window.goatcounter = {{ path: function (p) {{ return location.host + p }} }}</script>
  <script data-goatcounter="https://jefframes.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>{ld}
</head>
<body>
  <nav class="nav">
    <div class="wrap nav-inner">
      <a class="brand" href="{BASE}/"><img src="{BASE}/assets/app-icon.png" alt="" />Reel Drinks</a>
      <div class="nav-links">
        <a class="nav-link wide-only" href="{BASE}/#features">Features</a>
        <a class="nav-link wide-only" href="{BASE}/christmas-movie-cocktails/">Christmas movies</a>
        <a class="nav-link" href="{BASE}/support/">Support</a>
      </div>
    </div>
  </nav>
{body}
  <footer class="wrap">
    <span>© 2026 Reel Drinks · Made by <a href="https://www.jefframes.com/">Jeff Rames</a> · For adults of legal drinking age. Please drink responsibly.</span>
    <span class="footer-links"><a href="{BASE}/support/">Support</a> · <a href="{BASE}/press-kit/">Press kit</a> · <a href="{BASE}/privacy/">Privacy</a></span>
  </footer>
</body>
</html>
"""


def cta(site, page_name, heading="What can you make tonight?"):
    return f"""    <section class="cta">
      <h2>{e(heading)}</h2>
      <p>Reel Drinks pairs any movie with real cocktails, then checks your own bottles: what you can make tonight, what's one bottle away, and the bottle that would unlock the most drinks.</p>
      <div class="actions">{store_buttons(site, page_name, "cta")}</div>
    </section>"""


def recipe_block(recipe, categories):
    items = "".join(f'<li><span class="amt">{e(measure(i))}</span> {e(ingredient_name(i, categories))}</li>'
                    for i in recipe["ingredients"])
    steps = "".join(f"<li>{e(step)}</li>" for step in recipe["steps"])
    return f"""<div class="recipe">
          <div><h4>Ingredients</h4><ul class="ingredients">{items}</ul></div>
          <div><h4>Method</h4><ol class="steps">{steps}</ol></div>
        </div>"""


def recipe_ld(drink, film, categories):
    recipe = drink["recipe"]
    return {
        "@type": "Recipe",
        "name": f"{drink['name']} ({recipe['name']})",
        "description": drink["blurb"] or f"A {recipe['name']} to drink with {film['title']}.",
        "recipeCategory": "Cocktail",
        "keywords": f"{film['title']} cocktail, {recipe['name']}, movie night drinks",
        "recipeIngredient": [f"{measure(i)} {ingredient_name(i, categories)}".strip() for i in recipe["ingredients"]],
        "recipeInstructions": [{"@type": "HowToStep", "text": step} for step in recipe["steps"]],
        "author": {"@type": "Organization", "name": "Reel Drinks"},
    }


def film_page(film, drinks, answer, lists, films_by_id, picks_by_film, categories, site):
    cards = []
    for index, drink in enumerate(drinks):
        recipe = drink["recipe"]
        meta = " · ".join(part for part in [recipe["name"], glass_label(recipe.get("glass"))] if part)
        signature = drink.get("signature")
        tag = ""
        if signature:
            label = "On screen" if signature.get("onScreen") else "From the book"
            tag = f'<span class="tag">{label}</span>'
        tag += bonus_labels(drink)
        garnish = f'<p class="garnish"><strong>Garnish:</strong> {e(recipe["garnish"])}</p>' if recipe.get("garnish") else ""
        touch = drink.get("touch")
        tip = ""
        if touch:
            extra = touch.get("extra")
            item = f'<p>Extra ingredient · {e(extra["amount"])} {e(extra["name"].lower())}</p>' if extra else ""
            tip = f"""<div class="cut">
          <p class="eyebrow">Optional touch</p>
          <h4>{e(touch['title'])}</h4>{item}
          <p>{e(touch['reason'])}</p>
          <p>{e(touch['how'])}</p>
        </div>"""
        before = tip if touch and touch.get("before") else ""
        cut = ""
        if "cut" in drink:
            c = drink["cut"]
            cut = f"""
        <div class="cut">
          <p class="eyebrow">Director's Cut</p>
          <h4>{e(c['name'])} <span class="muted">· {e(c['recipeData']['name'])}</span></h4>
          <p>{e(c['note'])} {e(c['how'])}</p>
          {recipe_block(c['recipeData'], categories)}
        </div>"""
        extras = ("        " + garnish + ("" if before else tip)).rstrip()
        cards.append(f"""      <details class="drink"{' open' if index == 0 else ''}>
        <summary>
          <span class="num">{index + 1:02d}</span>
          <span class="title"><span class="name">{e(drink['name'])}</span>{tag}<span class="meta">{e(meta)}</span>
          <span class="blurb">{e(drink['blurb'])}</span></span>
        </summary>
        {before}{recipe_block(recipe, categories)}
{extras}{cut}
      </details>""")

    reasons = "".join(f"<li>{e(reason)}</li>" for reason in answer.get("reasons", [])[:4])
    reason_list = f'      <ul class="reasons">{reasons}</ul>' if reasons else ""
    more = []
    for film_list in lists:
        if film["id"] not in film_list["films"]:
            continue
        others = [films_by_id[i] for i in film_list["films"] if i != film["id"] and i in picks_by_film][:6]
        links = "".join(f'<li><a href="{BASE}/pairings/{o["slug"]}/">{e(o["title"])}</a></li>' for o in others)
        more.append(f"""    <section class="more">
      <h2>More from <a href="{BASE}/{film_list['slug']}/">{e(film_list['title'])}</a></h2>
      <ul class="more-list">{links}</ul>
    </section>""")

    top = drinks[0]
    title = f"What to Drink with {film['title']} ({film['year']}): Cocktail Pairings | Reel Drinks"
    description = (f"Cocktails to drink with {film['title']} ({film['year']}), led by the {top['name']}, "
                   f"a {top['recipe']['name']}. Real recipes with ingredients and steps.")
    body = f"""  <main class="shell">
    <header class="hero">
      <p class="eyebrow">Now pairing</p>
      <h1>{e(film['title'])} <span class="year">{film['year']}</span></h1>
      <p class="lede">{len(drinks)} real cocktails to drink with {e(film['title'])}, each one matched to the film.</p>
{reason_list}
    </header>
    <section class="lineup">
{chr(10).join(cards)}
    </section>
{cta(site, "film")}
{chr(10).join(more)}
  </main>"""
    json_ld = {"@context": "https://schema.org", "@graph": [recipe_ld(d, film, categories) for d in drinks]}
    return page(title, description, f"{BASE}/pairings/{film['slug']}/", body, json_ld)


def bonus_labels(drink):
    labels = []
    if "touch" in drink:
        labels.append("Optional · " + drink["touch"]["title"])
    if "cut" in drink:
        labels.append("Director’s Cut · " + drink["cut"]["name"])
    return "".join(f'<span class="bonus">{e(label)}</span>' for label in labels)


def film_card(film, drink, show_blurb=False):
    blurb = f'<span class="card-blurb">{e(drink["blurb"])}</span>' if show_blurb else ""
    return f"""      <a class="card" href="{BASE}/pairings/{film['slug']}/">
        <span class="card-film">{e(film['title'])} <span class="year">{film['year']}</span></span>
        <span class="card-drink">{e(drink['name'])}</span>
        <span class="card-recipe">{e(drink['recipe']['name'])}</span>
        {blurb}{bonus_labels(drink)}
      </a>"""


def varied(films, picks_by_film):
    """Same-mood films often share a top pick (six Christmas films lead with Mulled Claret), so a grid of
    films shows each one's best drink the grid hasn't used yet. Each film's own page keeps its full lineup."""
    used, chosen = set(), []
    for film in films:
        drinks = picks_by_film[film["id"]]
        drink = next((d for d in drinks if d["recipe"]["id"] not in used), drinks[0])
        used.add(drink["recipe"]["id"])
        chosen.append((film, drink))
    return chosen


def list_page(film_list, lists, films_by_id, picks_by_film, site):
    films = [films_by_id[i] for i in film_list["films"] if i in picks_by_film]
    grids = []
    sections = film_list.get("sections", {})
    for film, drink in varied(films, picks_by_film):
        heading = sections.get(film["id"])
        if heading or not grids:
            grids.append((heading, []))
        grids[-1][1].append(film_card(film, drink, show_blurb=True))
    content = ""
    for heading, cards in grids:
        if heading:
            content += f'    <h2 class="section-title">{e(heading)}</h2>\n'
        content += f'    <div class="grid">{chr(10).join(cards)}</div>\n'
    related = "".join(f'<a href="{BASE}/{other["slug"]}/">{e(other["title"])} →</a>'
                      for other in lists if other != film_list)
    body = f"""  <main class="shell">
    <header class="hero">
      <p class="eyebrow">Staff picks</p>
      <h1>{e(film_list['title'])}</h1>
      <p class="lede">{e(film_list['intro'])}</p>
    </header>
{content}
    <p class="more">{related}</p>
{cta(site, "list", "Pair any movie with what's on your shelf")}
  </main>"""
    json_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": film_list["title"],
               "itemListElement": [{"@type": "ListItem", "position": n + 1, "url": absolute(f"{BASE}/pairings/{f['slug']}/")}
                                   for n, f in enumerate(films)]}
    return page(f"{film_list['title']}: A Drink for Every Film | Reel Drinks",
                film_list["description"], f"{BASE}/{film_list['slug']}/", body, json_ld)


def landing_page(films, lists, picks_by_film, site):
    featured = [f for f in films if f["id"] in picks_by_film][:6]
    cards = "\n".join(film_card(f, d, show_blurb=True) for f, d in varied(featured, picks_by_film))
    list_links = "".join(f'<a class="button ghost" href="{BASE}/{l["slug"]}/">{e(l["title"])} →</a>' for l in lists)
    return page(f"{marketing.APP_STORE_TITLE} | Cocktail Pairings for Any Film",
                "Reel Drinks pairs movies with real, established cocktail recipes, then shows what you can make with the bottles you have. For iPhone.",
                f"{BASE}/", marketing.home_body(site, cards, list_links), marketing.home_ld(site))


def support_page(site):
    return page("Reel Drinks Support: Help and FAQ",
                "Help with Reel Drinks: pairings, the Back Bar, iCloud sync and contacting support.",
                f"{BASE}/support/", marketing.support_body(site), marketing.support_ld())


def press_page(site):
    return page("Reel Drinks Press Kit",
                "Press kit for Reel Drinks, the iPhone app that pairs movies with real cocktails: descriptions, screenshots, app icon and contact.",
                f"{BASE}/press-kit/", marketing.press_body(site), image="assets/press/reel-drinks-icon-1024.png")


def sitemap(paths):
    urls = "".join(f"  <url><loc>{absolute(p)}</loc></url>\n" for p in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def relative_links(text, path):
    """Pages are written with /reel-drinks/... links, made relative here so the same files work at
    www.jefframes.com/reel-drinks/ and at reeldrinks.xyz (served through _workers/reeldrinks-site)."""
    up = "../" * (len(path.relative_to(OUT).parts) - 1) or "./"
    return re.sub(r'(href|src)="/reel-drinks/', lambda match: f'{match.group(1)}="{up}', text)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(relative_links(text, path) if path.suffix == ".html" else text)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="re-fetch every stored answer")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    args = parser.parse_args()

    config = json.loads((DATA / "films.json").read_text())
    catalog = json.loads(args.catalog.read_text())
    recipes = {r["id"]: r for r in catalog["recipes"]}
    categories = {c["id"]: c for c in catalog["categories"]}
    films, lists = config["films"], config.get("lists", [])
    marketing.CANONICAL_ROOT = config.get("canonicalURL") or marketing.CANONICAL_ROOT
    site = {key: config.get(key) for key in ("betaURL", "appStoreURL", "supportEmail", "screenshots")}
    for film in films:
        film.setdefault("slug", slugify(film["title"]))
    films_by_id = {f["id"]: f for f in films}

    edits = json.loads((DATA / "holiday-edit.json").read_text())
    answers = load_answers(films, catalog["version"], args.refresh)
    picks_by_film = {}
    for film in films:
        if film["id"] in answers:
            drinks = lineup(answers[film["id"]], recipes, edits.get(film["id"], {}))
            if drinks:
                picks_by_film[film["id"]] = drinks

    paths = [f"{BASE}/", f"{BASE}/support/", f"{BASE}/press-kit/"]
    for film in films:
        if film["id"] not in picks_by_film:
            continue
        write(OUT / "pairings" / film["slug"] / "index.html",
              film_page(film, picks_by_film[film["id"]], answers[film["id"]], lists, films_by_id, picks_by_film, categories, site))
        paths.append(f"{BASE}/pairings/{film['slug']}/")
    for film_list in lists:
        write(OUT / film_list["slug"] / "index.html", list_page(film_list, lists, films_by_id, picks_by_film, site))
        paths.append(f"{BASE}/{film_list['slug']}/")
    write(OUT / "index.html", landing_page(films, lists, picks_by_film, site))
    write(OUT / "support" / "index.html", support_page(site))
    write(OUT / "press-kit" / "index.html", press_page(site))
    write(OUT / "sitemap.xml", sitemap(paths))
    write(OUT / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {absolute(f'{BASE}/sitemap.xml')}\n")
    print(f"Built {len(picks_by_film)} film pages, {len(lists)} lists, home, support, press kit and sitemap in {OUT}")


if __name__ == "__main__":
    main()
