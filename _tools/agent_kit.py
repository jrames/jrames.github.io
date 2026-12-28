"""Build an agent-branded moving kit: the US Letter printables plus the agent's web page.

    python _tools/agent_kit.py path/to/brand.json [--previews]

The admin site (_workers/agent-admin) runs this same file in the browser, so a kit made
there and one made here are identical. Keep it free of anything Pyodide can't import.

Keep agent configs and images out of this public repo until the agent has approved them.
Config keys: slug, name, brokerage (required); title, city, cell, office, website, headshot,
logo, band ("black", "white", or "brown"; chosen from the logo when absent), program (the
MLS paying for the kit, used to group App Store campaigns), out_dir. The derived lines
(line2, line3, footer, badge_lines, label_credit, agent_ref) can be set to override them.
"""

import hashlib
import json
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps
from reportlab.lib.pagesizes import letter

import box_tracker_printables as sheets

SITE = "https://movingboxtracker.com/"
SEP = "  ·  "


def slugify(text):
    text = text.replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def campaign_token(*parts):
    """Apple allows 30 characters. A clipped name gets a short hash so two agents with
    similar long names never share a campaign."""
    token = "-".join(parts)
    if len(token) <= 30:
        return token
    return token[:25].rstrip("-") + "-" + hashlib.sha1(token.encode()).hexdigest()[:4]


def clean_url(url):
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or "." not in (parts.hostname or ""):
        raise ValueError(f"The website address doesn't look right: {url}")
    return url


def format_phone(phone):
    """(210) 555-5555 for any US number. Anything else, such as a number from another
    country, stays as typed. public/phone.js in the admin does the same as you type."""
    match = re.fullmatch(
        r"(?:\+?1[\s.-]*)?\(?(\d{3})\)?[\s./-]*(\d{3})[\s.-]*(\d{4})(?:[\s,]*(?:extension|ext\.?|x|#)\s*(\d+))?",
        phone, re.IGNORECASE)
    if not match:
        return phone
    area, prefix, line, extension = match.groups()
    return f"({area}) {prefix}-{line}" + (f" ext. {extension}" if extension else "")


def complete_brand(config):
    """Fill in every derived line, so a form only has to ask for the basics."""
    brand = {k: v.strip() if isinstance(v, str) else v for k, v in config.items()}
    for key in ("name", "brokerage"):
        if not brand.get(key):
            raise ValueError(f"Missing {key}")
    brand["slug"] = slugify(brand.get("slug") or brand["name"])
    if not brand["slug"]:
        raise ValueError("The page address needs at least one letter or number")
    brand["url"] = clean_url(brand.get("url") or brand.get("website"))
    host = (urlsplit(brand["url"]).hostname or "").removeprefix("www.")
    for key in ("cell", "office"):
        brand[key] = format_phone(brand.get(key) or "")
    cell, office = brand["cell"], brand["office"]
    main_phone = cell or office
    labeled = f"Cell {cell}" if cell else f"Office {office}" if office else ""

    def join(*parts):
        return SEP.join(p for p in parts if p)

    derived = {
        "line2": join(brand["brokerage"], brand.get("city")),
        "line3": join(cell and f"Cell {cell}", office and f"Office {office}", host),
        "footer": join(f"Compliments of {brand['name']}, {brand['brokerage']}", labeled),
        "badge_lines": [line for line in (brand["brokerage"], labeled) if line],
        "label_credit": join(f"From {brand['name']}, {brand['brokerage']}", main_phone),
        "agent_ref": f"{brand['name'].split()[0]} at {main_phone}" if main_phone else brand["name"].split()[0],
    }
    for key, value in derived.items():
        brand.setdefault(key, value)
    program = slugify(brand.get("program") or "")
    for kind in ("pdf", "web"):
        # Per MLS when there is one: Apple hides a campaign until it has five downloads, so
        # one campaign per agent would mostly report nothing.
        token = campaign_token("mls", program, kind) if program else campaign_token(kind, "agent", brand["slug"])
        brand.setdefault(f"{kind}_campaign", token)
    return brand


# --- Banner color -----------------------------------------------------------------------

def _luminance(rgb):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _band_luminance(name):
    fill = sheets.BANDS[name]["fill"]
    return _luminance([int(fill[i:i + 2], 16) for i in (1, 3, 5)])


def _is_close(a, b, limit=30):
    return max(abs(x - y) for x, y in zip(a[:3], b[:3])) <= limit


def check_logo(path):
    """Pick a default banner for a logo, and warn about the choices that would look wrong.
    Returns {"band": name, "warnings": {band: message}}."""
    logo = Image.open(path).convert("RGBA")
    logo.thumbnail((160, 160))
    w, h = logo.size
    pixels = list(getattr(logo, "get_flattened_data", logo.getdata)())
    solid = [p for p in pixels if p[3] > 200]
    if not solid:
        raise ValueError("The logo looks completely transparent")

    if len(solid) > 0.98 * len(pixels):
        # No transparency: what matters is the box the logo is sitting in.
        border = pixels[:w] + pixels[-w:] + pixels[::w] + pixels[w - 1::w]
        backdrop = sorted(border, key=_luminance)[len(border) // 2]
        uniform = sum(_is_close(p, backdrop) for p in border) > 0.85 * len(border)
        dark = uniform and _luminance(backdrop) < 0.05
        warnings = {}
        for name, colors in sheets.BANDS.items():
            fill = [int(colors["fill"][i:i + 2], 16) for i in (1, 3, 5)]
            if not (uniform and _is_close(backdrop, fill, 12)):
                warnings[name] = "This logo has its own solid background, so it will show as a box on this color. A transparent PNG looks better."
        return {"band": "black" if dark else "white", "warnings": warnings}

    levels = [_luminance(p) for p in solid]
    visible = {}
    for name in sheets.BANDS:
        band = _band_luminance(name)
        visible[name] = sum(_contrast(level, band) >= 2.5 for level in levels) / len(levels)
    # Most logos are drawn for white paper, so white wins unless black is clearly better.
    # Brown is offered but never the default: it competes with a brokerage's own colors.
    band = "white" if visible["white"] >= visible["black"] - 0.05 else "black"
    warnings = {name: "Part of this logo will be hard to see on this color."
                for name, share in visible.items() if share < 0.75}
    return {"band": band, "warnings": warnings}


def prepare_images(brand, out_dir):
    """Normalize uploads to one small headshot JPG and one logo PNG, trimmed of empty edges."""
    if brand.get("headshot"):
        photo = ImageOps.exif_transpose(Image.open(brand["headshot"])).convert("RGB")
        photo.thumbnail((900, 1200))
        brand["headshot"] = str(out_dir / "headshot.jpg")
        photo.save(brand["headshot"], quality=88)
    if brand.get("logo"):
        logo = ImageOps.exif_transpose(Image.open(brand["logo"])).convert("RGBA")
        edges = logo.getchannel("A").getbbox()
        if edges:
            logo = logo.crop(edges)
        logo.thumbnail((900, 600))
        brand["logo"] = str(out_dir / "logo.png")
        logo.save(brand["logo"])
        if brand.get("band") not in sheets.BANDS:
            brand["band"] = check_logo(brand["logo"])["band"]
    if brand.get("band") not in sheets.BANDS:
        brand["band"] = "black"


# --- Sheets -----------------------------------------------------------------------------

def build_sheets(brand, out_dir):
    """Write the branded PDFs and return {file name: page count}."""
    campaign = brand["pdf_campaign"]
    pages = {}

    def out(name, count=1):
        pages[name] = count
        return out_dir / name

    # The agent's own name and number turn the generic "ask your agent" step into a reason
    # for the client to call them.
    sections = tuple((head, tuple(item.replace("your agent", brand["agent_ref"]) for item in items))
                     for head, items in sheets.MOVING_CHECKLIST)
    checklist = ("Moving Checklist", sheets.CHECKLIST_SUBTITLE, sections, campaign, sheets.CHECKLIST_PROMO)
    pages["moving-checklist.pdf"] = sheets.checklist_doc(out_dir / "moving-checklist.pdf", letter, *checklist, brand=brand)
    pages["moving-checklist-large-print.pdf"] = sheets.checklist_doc(
        out_dir / "moving-checklist-large-print.pdf", letter, *checklist, brand=brand, body=18, columns=1)
    sheets.organization_guide(out("moving-box-organization-guide.pdf", 2), brand=brand, campaign=campaign)
    sheets.table_sheet(out("moving-inventory-list.pdf", 2), letter, "Moving Inventory List",
                       "List what you own room by room: what it is, how many, which box it's in, its condition, and a rough value.",
                       (("Name", 3), ("Moving day", 2), ("Page", 1)), sheets.ITEM_COLUMNS, campaign, sheets.ITEM_PROMO, pages=2, brand=brand)
    sheets.table_sheet(out("moving-box-inventory-checklist.pdf"), letter, "Moving Box Inventory",
                       "Number every box, note its room and contents, and tick it off as it's packed and as it arrives.",
                       (("Move", 250), ("Moving day", 150), ("Page", 70)), sheets.BOX_COLUMNS, campaign, sheets.BOX_PROMO, brand=brand)
    sheets.label_sheet(out("moving-box-labels-letter.pdf"), sheets.PLAIN_LETTER, "Moving Box Labels – Letter paper", cut_lines=True, brand=brand)
    sheets.label_sheet(out("moving-box-labels-avery-5164.pdf"), sheets.AVERY_5164, "Moving Box Labels – Avery 5164 / 8164", cut_lines=False, brand=brand)
    sheets.label_sheet(out("moving-box-labels-avery-5168.pdf"), sheets.AVERY_5168, "Moving Box Labels – Avery 5168 / 8168", cut_lines=False, brand=brand)
    sheets.handling_sheet(out("moving-box-handling-labels-avery-5164.pdf"), sheets.AVERY_5164, "Fragile, This Side Up, Open First – Avery 5164 / 8164", cut_lines=False, brand=brand)
    sheets.handling_sheet(out("moving-box-handling-labels-letter.pdf"), sheets.AVERY_5164, "Fragile, This Side Up, Open First – Letter paper", cut_lines=True, brand=brand)
    sheets.table_sheet(out("pcs-move-inventory.pdf", 2), letter, "PCS Move Inventory",
                       "Your own record of what you own, matched to the movers' tag numbers. Keep it with your orders.",
                       (("Name", 3), ("Pickup date", 2), ("Shipment", 2), ("Page", 1)), sheets.PCS_COLUMNS, campaign, sheets.ITEM_PROMO, pages=2, brand=brand)
    return pages


# --- Web page ---------------------------------------------------------------------------

def tel(phone):
    digits = re.sub(r"\D", "", re.split(r"(?i)\s*(?:x|ext)", phone)[0])
    if len(digits) == 10:
        return f"tel:+1{digits}"
    # A short local number has no country code, so a plus sign would dial the wrong place.
    return f"tel:+{digits}" if len(digits) > 10 else f"tel:{digits}"


def agent_page(brand, pages):
    template = Path(__file__).with_name("agent_page.html").read_text(encoding="utf-8")
    e = lambda value: escape(value or "", quote=True)
    slug, first = brand["slug"], brand["name"].split()[0]
    cell, office, url = brand.get("cell"), brand.get("office"), brand["url"]
    phone = cell or office
    band = sheets.BANDS[brand["band"]]

    def click(name):
        return f'data-goatcounter-click="{e(slug)}-{name}"'

    actions = []
    if cell:
        actions.append(f'<a href="{tel(cell)}" {click("call-cell")}>Cell {e(cell)}</a>')
    if office:
        actions.append(f'<a href="{tel(office)}" {click("call-office")}>Office {e(office)}</a>')
    if url:
        actions.append(f'<a href="{e(url)}" {click("profile")}>Visit website</a>')
    if actions:
        actions[0] = actions[0].replace("<a ", '<a class="primary" ', 1)

    role = ", ".join(v for v in (brand.get("title"), brand["brokerage"]) if v)
    nav_photo = '<img src="headshot.jpg" alt="" />' if brand.get("headshot") else ""
    nav_name = f'{nav_photo}{e(brand["name"])}'
    values = {
        "NAME": e(brand["name"]),
        "SLUG": e(slug),
        "BROKERAGE": e(brand["brokerage"]),
        "ROLE": e(role),
        "META": e(" · ".join(v for v in (role, brand.get("city")) if v)),
        "PAGE_URL": f"{SITE}agents/{slug}/",
        "SITE": SITE,
        "APP_LINK": e(sheets.app_store_link(brand["web_campaign"])),
        "BAND_FILL": band["fill"], "BAND_TEXT": band["text"], "BAND_SOFT": band["soft"],
        "BAND_EDGE": band["edge"] or band["fill"],
        "NAV_NAME": f'<a class="agent-nav-name" href="{e(url)}" {click("nav-profile")}>{nav_name}</a>' if url
                    else f'<span class="agent-nav-name">{nav_name}</span>',
        "NAV_CALL": f'<a class="call" href="{tel(phone)}" {click("nav-call")}>Call {e(first)}</a>' if phone else "",
        "PHOTO": f'<img class="photo" src="headshot.jpg" alt="{e(brand["name"])}" />' if brand.get("headshot") else "",
        "LOGO": f'<img class="logo" src="logo.png" alt="{e(brand["brokerage"])}" />' if brand.get("logo") else "",
        "ACTIONS": "\n            ".join(actions),
        "FOOTER_CALL": f'<a href="{tel(phone)}">{e(phone)}</a>' if phone else "",
    }
    for name, count in pages.items():
        key = "PAGES_" + name.removesuffix(".pdf").upper().replace("-", "_")
        values[key] = f"{count} page" + ("" if count == 1 else "s")
    # One pass, so text an agent typed is never treated as a placeholder itself.
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


def build_kit(config, out_dir):
    """Write the whole kit to out_dir. Returns the completed brand and the PDF page counts."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    brand = complete_brand(config)
    prepare_images(brand, out_dir)
    pages = build_sheets(brand, out_dir)
    (out_dir / "index.html").write_text(agent_page(brand, pages), encoding="utf-8")
    return brand, pages


def main():
    config = json.loads(Path(sys.argv[1]).read_text())
    out_dir = Path(config["out_dir"])
    brand, pages = build_kit(config, out_dir)
    if "--previews" in sys.argv:
        sheets.write_previews([out_dir / name for name in pages], out_dir)
    print(f"Wrote the {brand['name']} kit ({len(pages)} PDFs, {brand['band']} banner) to {out_dir}")


if __name__ == "__main__":
    main()
