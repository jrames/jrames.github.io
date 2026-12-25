"""Generate the free Box Tracker printable PDFs in box-tracker/printables/.

Usage (from the repo root):
    python3 -m venv /tmp/printables-venv
    /tmp/printables-venv/bin/pip install reportlab qrcode pillow
    /tmp/printables-venv/bin/python _tools/box_tracker_printables.py

Preview images (box-tracker/assets/printables/*.jpg, 900 px tall) come from page 1 of each
PDF; `--previews` renders them too (needs `pip install pypdfium2`).

Agent-branded kits (the same sheets plus a web page) are built by agent_kit.py.

Avery geometry comes from the gLabels Avery US template database and matches the
in-app label layouts (BoxTracker LabelPageLayout.Template), so app-printed and
hand-written labels fit the same sticker sheets.
"""

import sys
from pathlib import Path

import qrcode
from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "box-tracker" / "printables"
PREVIEWS = ROOT / "box-tracker" / "assets" / "printables"
ICON = ROOT / "box-tracker" / "assets" / "app" / "app-icon.png"

# Add the App Store Connect provider token (App Analytics > Campaigns > Generate link)
# so `ct` installs are attributed in App Analytics. Apple ignores `ct` without `pt`.
PROVIDER_TOKEN = "119038783"
APP_STORE_URL = "https://apps.apple.com/app/apple-store/id6762944912"
SITE_URL = "movingboxtracker.com"

INK = HexColor("#161718")
# Print standard: half of home buyers are over 59, so body type is 12 pt, nothing is under 8.5, text is at least 7:1 on its background, and lines people write
# on are at least 3:1.
MUTED = HexColor("#45474c")
RULE = HexColor("#8a857d")
OUTLINE = HexColor("#cfc8bf")  # decorative edges only
WARM_DEEP = HexColor("#6f3f10")
BODY = 12
SMALL = 10
WARM_SOFT = HexColor("#f4e8d8")

INCH = 72


def app_store_link(campaign):
    params = f"?ct={campaign}&mt=8"
    if PROVIDER_TOKEN:
        params = f"?pt={PROVIDER_TOKEN}&ct={campaign}&mt=8"
    return APP_STORE_URL + params


def link_area(c, url, x, y, w, h):
    """Make a region tappable. A QR code can't be scanned from the screen it's displayed on,
    and these PDFs are often read on the phone they were emailed or downloaded to."""
    c.linkURL(url, (x, y, x + w, y + h), relative=0, thickness=0)


def qr_image(url):
    img = qrcode.make(url, border=0, box_size=12)
    return ImageReader(img.get_image())


class Sheet:
    def __init__(self, page_size, label_w, label_h, origin_x, origin_y, col_gap, row_gap, cols, rows, radius):
        self.page_size = page_size
        self.label_w, self.label_h = label_w, label_h
        self.origin_x, self.origin_y = origin_x, origin_y
        self.col_gap, self.row_gap = col_gap, row_gap
        self.cols, self.rows = cols, rows
        self.radius = radius

    def frames(self):
        page_h = self.page_size[1]
        for row in range(self.rows):
            for col in range(self.cols):
                x = self.origin_x + col * (self.label_w + self.col_gap)
                top = self.origin_y + row * (self.label_h + self.row_gap)
                yield x, page_h - top - self.label_h  # reportlab's origin is bottom-left


AVERY_5164 = Sheet(letter, 4 * INCH, 240, 11.25, 36, 13.5, 0, 2, 3, 9)
AVERY_5168 = Sheet(letter, 3.5 * INCH, 5 * INCH, 36, 36, 36, 0, 2, 2, 4.5)
PLAIN_LETTER = Sheet(letter, 3.75 * INCH, 4.875 * INCH, 0.4 * INCH, 0.5 * INCH, 0.2 * INCH, 0.25 * INCH, 2, 2, 6)
_a4_w, _a4_h = A4
_a4_margin, _a4_gap = 0.4 * INCH, 0.2 * INCH
PLAIN_A4 = Sheet(
    A4,
    (_a4_w - 2 * _a4_margin - _a4_gap) / 2,
    (_a4_h - 2 * 0.5 * INCH - 0.25 * INCH) / 2,
    _a4_margin, 0.5 * INCH, _a4_gap, 0.25 * INCH, 2, 2, 6,
)


def small_caps(c, text, x, y, size=9, color=MUTED):
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", size)
    c.drawString(x, y, text.upper())


def caption(c, text, x, y, size=SMALL, color=MUTED):
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", size)
    c.drawString(x, y, text)


def fit_size(c, text, width, size, smallest, font="Helvetica"):
    """The largest size that fits `width`, but never below `smallest`."""
    while size > smallest and c.stringWidth(text, font, size) > width:
        size -= 0.25
    return size


def fitted_text(c, text, x, y, width, size, smallest, font="Helvetica"):
    """One line of text, shrunk and then truncated so long names never run into anything."""
    size = fit_size(c, text, width, size, smallest, font)
    while text and c.stringWidth(text, font, size) > width:
        text = text.rstrip("….")[:-1].rstrip() + "…"
        if text == "…":
            return size
    c.setFont(font, size)
    c.drawString(x, y, text)
    return size


def text_field(c, name, x, y, w, h, size=11, tooltip=""):
    c.acroForm.textfield(
        name=name, tooltip=tooltip or name, x=x, y=y, width=w, height=h,
        borderWidth=0, borderColor=None, fillColor=None, textColor=INK,
        fontName="Helvetica", fontSize=size, forceBorder=False,
    )


FRAGILE_RED = HexColor("#b3261e")
HANDLING_FLAGS = (
    ("fragile", "Fragile", "Handle with care", FRAGILE_RED),
    ("up", "This side up", "Keep upright", INK),
    ("first", "Open first", "Unpack this box first", WARM_DEEP),
)


def credit_lines(c, credit, width):
    """The credit on one line, or split before the phone number so it is never cut off."""
    if c.stringWidth(credit, "Helvetica", 8.5) <= width or "·" not in credit:
        return [credit]
    who, _, phone = credit.rpartition("·")
    who = who.strip()
    if c.stringWidth(who, "Helvetica", 8.5) > width:
        who = who.partition(",")[0]  # the agent's name matters more than a clipped brokerage
    return [who, phone.strip()]


def draw_label(c, index, x, y, w, h, radius, cut_lines, brand=None):
    # Outline: a cut guide on plain paper; a faint die-cut match on sticker sheets.
    c.saveState()
    if cut_lines:
        c.setDash(4, 3)
        c.setStrokeColor(MUTED)
        c.setLineWidth(0.6)
    else:
        c.setStrokeColor(OUTLINE)
        c.setLineWidth(0.5)
    c.roundRect(x, y, w, h, radius)
    c.restoreState()

    pad = 15
    left, right, top = x + pad, x + w - pad, y + h - pad

    # Header band: room on the left, a big box number on the right.
    band_h = 56
    band_y = top - band_h
    c.setFillColor(WARM_SOFT)
    c.roundRect(left, band_y, right - left, band_h, 6, stroke=0, fill=1)

    swatch = 20
    c.setStrokeColor(WARM_DEEP)
    c.setFillColor(white)
    c.setLineWidth(0.9)
    c.roundRect(left + 10, band_y + band_h - 9 - swatch, swatch, swatch, 3, stroke=1, fill=1)
    caption(c, "Color", left + 7, band_y + 9, size=9.5, color=WARM_DEEP)

    box_w = 76
    room_left = left + 44
    room_right = right - box_w - 14
    caption(c, "Room", room_left, band_y + band_h - 16, color=WARM_DEEP)
    c.setStrokeColor(WARM_DEEP)
    c.line(room_left, band_y + 10, room_right, band_y + 10)
    text_field(c, f"room_{index}", room_left, band_y + 11, room_right - room_left, 24, size=15, tooltip="Room")

    box_x = right - box_w - 6
    c.setFillColor(white)
    c.roundRect(box_x, band_y + 6, box_w, band_h - 12, 5, stroke=1, fill=1)
    caption(c, "Box #", box_x + 6, band_y + band_h - 18, color=WARM_DEEP)
    text_field(c, f"box_{index}", box_x + 8, band_y + 8, box_w - 14, 25, size=20, tooltip="Box number")

    # Footer: checkboxes, then the small credit line.
    footer_y = y + pad - 2
    credit = f"Scannable QR labels: {SITE_URL}"
    credit_url = f"https://{SITE_URL}/"
    if brand:
        credit, credit_url = brand["label_credit"], brand.get("url") or credit_url
    lines = credit_lines(c, credit, right - left)
    c.setFillColor(MUTED)
    link_area(c, credit_url, left, footer_y - 2, right - left, 11 * len(lines))
    for i, line in enumerate(reversed(lines)):
        fitted_text(c, line, left, footer_y + i * 11, right - left, 9.5, 8.5)
    footer_y += 11 * (len(lines) - 1)

    # Handling flags get their own rows at a size movers can read; that costs a contents
    # line or two, which matter less than a missed Fragile.
    flag_gap = 18
    for i, (key, label, hint, color) in enumerate(reversed(HANDLING_FLAGS)):
        fy = footer_y + 17 + i * flag_gap
        c.acroForm.checkbox(
            name=f"{key}_{index}", tooltip=label, x=left, y=fy - 1.5, size=13, buttonStyle="check",
            borderWidth=1, borderColor=color, fillColor=white, textColor=color, forceBorder=True,
        )
        c.setFillColor(color)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(left + 20, fy + 1, label.upper())
        c.setFillColor(MUTED)
        c.setFont("Helvetica", SMALL)
        c.drawString(left + 20 + c.stringWidth(label.upper(), "Helvetica-Bold", 12) + 7, fy + 1, hint)
    checks_y = footer_y + 17 + (len(HANDLING_FLAGS) - 1) * flag_gap

    # Contents: ruled lines, each a single-line field so typed text sits on its rule.
    caption(c, "Contents", left, band_y - 14)
    line_gap = 19
    rule_y = band_y - 14 - line_gap
    line = 0
    c.setStrokeColor(RULE)
    c.setLineWidth(0.7)
    while rule_y > checks_y + 16:
        c.line(left, rule_y, right, rule_y)
        text_field(c, f"contents_{index}_{line}", left, rule_y + 1, right - left, line_gap - 3, size=11, tooltip="Contents")
        rule_y -= line_gap
        line += 1


def up_arrow(c, cx, base_y, size, color):
    c.setFillColor(color)
    shaft = size * 0.22
    head_h = size * 0.45
    path = c.beginPath()
    path.moveTo(cx - shaft / 2, base_y)
    path.lineTo(cx + shaft / 2, base_y)
    path.lineTo(cx + shaft / 2, base_y + size - head_h)
    path.lineTo(cx + size * 0.38, base_y + size - head_h)
    path.lineTo(cx, base_y + size)
    path.lineTo(cx - size * 0.38, base_y + size - head_h)
    path.lineTo(cx - shaft / 2, base_y + size - head_h)
    path.close()
    c.drawPath(path, stroke=0, fill=1)


def draw_handling_label(c, kind, x, y, w, h, radius, cut_lines, brand=None):
    _, label, hint, color = next(f for f in HANDLING_FLAGS if f[0] == kind)
    c.saveState()
    if cut_lines:
        c.setDash(4, 3)
        c.setStrokeColor(MUTED)
        c.setLineWidth(0.6)
    else:
        c.setStrokeColor(OUTLINE)
        c.setLineWidth(0.5)
    c.roundRect(x, y, w, h, radius)
    c.restoreState()

    inset = 14
    c.setStrokeColor(color)
    c.setLineWidth(3)
    c.roundRect(x + inset, y + inset, w - 2 * inset, h - 2 * inset, 8, stroke=1, fill=0)
    cx = x + w / 2
    word = label.upper()
    size = 40
    while c.stringWidth(word, "Helvetica-Bold", size) > w - 2 * inset - 24:
        size -= 1
    mid = y + h / 2
    if kind == "up":
        arrow = 38
        for dx in (-w * 0.18, w * 0.18):
            up_arrow(c, cx + dx, mid + 8, arrow, color)
        word_y = mid - 26
    else:
        word_y = mid - size * 0.2
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", size)
    c.drawCentredString(cx, word_y, word)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 14)
    c.drawCentredString(cx, word_y - 22, hint)
    if brand:
        room = w - 2 * inset - 20
        for i, line in enumerate(reversed(credit_lines(c, brand["label_credit"], room))):
            size = fit_size(c, line, room, 9.5, 8.5)
            fitted_text(c, line, cx - min(room, c.stringWidth(line, "Helvetica", size)) / 2, y + inset + 9 + i * 11, room, 9.5, 8.5)


def handling_sheet(path, sheet, title, cut_lines, brand=None):
    c = canvas.Canvas(str(path), pagesize=sheet.page_size)
    c.setTitle(title)
    c.setAuthor(brand["name"] if brand else "Moving Box Tracker")
    c.setSubject("Printable Fragile, This Side Up, and Open First moving labels")
    kinds = [f[0] for f in HANDLING_FLAGS for _ in range(sheet.cols)]
    for i, (x, y) in enumerate(sheet.frames()):
        draw_handling_label(c, kinds[i % len(kinds)], x, y, sheet.label_w, sheet.label_h, sheet.radius, cut_lines, brand)
    c.showPage()
    c.save()


def label_sheet(path, sheet, title, cut_lines, brand=None):
    c = canvas.Canvas(str(path), pagesize=sheet.page_size)
    c.setTitle(title)
    c.setAuthor(brand["name"] if brand else "Moving Box Tracker")
    c.setSubject("Free printable moving box labels")
    for index, (x, y) in enumerate(sheet.frames()):
        draw_label(c, index, x, y, sheet.label_w, sheet.label_h, sheet.radius, cut_lines, brand)
    c.showPage()
    c.save()




def page_header(c, page_size, margin, title, subtitle, fields, top=None):
    page_w, page_h = page_size
    top = page_h - margin if top is None else top
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 23)
    c.drawString(margin, top - 20, title)
    lines = simpleSplit(subtitle, "Helvetica", 11, page_w - 2 * margin)
    c.setFont("Helvetica", 11)
    c.setFillColor(MUTED)
    for i, line in enumerate(lines):
        c.drawString(margin, top - 37 - i * 13.5, line)

    fields_y = top - 78 - (len(lines) - 1) * 13.5
    x = margin
    usable = page_w - 2 * margin
    gap = 20
    total = sum(share for _, share in fields)
    c.setLineWidth(0.8)
    for label, share in fields:
        w = (usable - gap * (len(fields) - 1)) * share / total
        # The caption sits on the line, so handwriting gets the whole height beside it.
        caption(c, label, x, fields_y + 3)
        indent = c.stringWidth(label, "Helvetica-Bold", SMALL) + 6
        c.setStrokeColor(RULE)
        c.line(x + indent, fields_y, x + w, fields_y)
        text_field(c, label.lower().replace(" ", "_").replace("#", "no"), x + indent, fields_y + 1, w - indent, 17, size=BODY, tooltip=label)
        x += w + gap
    return fields_y


def continued_header(c, page_size, margin, title, page, brand):
    """Later pages repeat only a short title line, so the space goes to larger type."""
    page_w, page_h = page_size
    y = page_h - margin - 6
    caption(c, f"{title}, page {page}", margin, y, size=11, color=INK)
    if brand:
        used = c.stringWidth(f"{title}, page {page}", "Helvetica-Bold", 11) + 24
        text = brand.get("footer", brand["name"])
        room = page_w - 2 * margin - used
        if c.stringWidth(text, "Helvetica", 9) > room and "," in text and "·" in text:
            text = text.partition(",")[0] + "  ·  " + text.rpartition("·")[2].strip()
        size = fit_size(c, text, room, SMALL, 9)
        c.setFillColor(MUTED)
        fitted_text(c, text, max(margin + used, page_w - margin - c.stringWidth(text, "Helvetica", size)), y, room, SMALL, 9)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(margin, y - 8, page_w - margin, y - 8)
    return y - 8


def promo_panel(c, x, y, w, h, campaign, headline, lines):
    """App promo with a QR code straight to the App Store."""
    c.setFillColor(HexColor("#f7f6f3"))
    c.setStrokeColor(OUTLINE)
    c.roundRect(x, y, w, h, 10, stroke=1, fill=1)
    qr = h - 22
    link = app_store_link(campaign)
    c.drawImage(qr_image(link), x + w - qr - 11, y + 11, qr, qr)
    link_area(c, link, x, y, w, h)
    if ICON.exists():
        # Downscale before embedding; the full-size icon alone adds ~600 KB to the PDF.
        icon = Image.open(ICON).convert("RGB")
        icon.thumbnail((144, 144))
        ix, iy = x + 14, y + h - 50
        c.saveState()
        clip = c.beginPath()
        clip.roundRect(ix, iy, 36, 36, 8)
        c.clipPath(clip, stroke=0, fill=0)
        c.drawImage(ImageReader(icon), ix, iy, 36, 36)
        c.restoreState()
    tx = x + 62
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(tx, y + h - 24, headline)
    c.setFont("Helvetica", 10.5)
    c.setFillColor(MUTED)
    text_w = w - (tx - x) - qr - 22
    wrapped = simpleSplit(" ".join(lines), "Helvetica", 10.5, text_w) + [f"Scan or tap the code, or visit {SITE_URL}"]
    for i, line in enumerate(wrapped):
        c.drawString(tx, y + h - 40 - i * 13, line)


def table_sheet(path, page_size, title, subtitle, fields, columns, campaign, promo, pages=1, brand=None):
    """A fillable table. `columns` is (name, width or None, is_checkbox); one None column
    takes the leftover width."""
    page_w, page_h = page_size
    margin = 0.55 * INCH
    c = canvas.Canvas(str(path), pagesize=page_size)
    c.setTitle(title)
    c.setAuthor(brand["name"] if brand else "Moving Box Tracker")

    table_left, table_right = margin, page_w - margin
    fixed = sum(w for _, w, _ in columns if w)
    widths = [w if w else (table_right - table_left - fixed) for _, w, _ in columns]
    promo_h = 92
    row_h = 25

    for page in range(pages):
        if page == 0:
            header_top = brand_header(c, page_size, margin, brand)
            header_y = page_header(c, page_size, margin, title, subtitle, fields, top=header_top) - 32
        else:
            header_y = continued_header(c, page_size, margin, title, page + 1, brand) - 26
        # Only the last page carries the promo; earlier pages use the space for rows.
        floor = margin + (promo_h + 14 if page == pages - 1 else 0)
        rows = int((header_y - floor) // row_h)

        c.setFillColor(WARM_SOFT)
        c.rect(table_left, header_y - 4, table_right - table_left, 20, stroke=0, fill=1)
        x = table_left
        for (name, _, _), w in zip(columns, widths):
            caption(c, name, x + 5, header_y + 2.5, color=WARM_DEEP)
            x += w

        c.setStrokeColor(RULE)
        c.setLineWidth(0.7)
        for r in range(rows):
            y = header_y - 4 - (r + 1) * row_h
            c.line(table_left, y, table_right, y)
            x = table_left
            for (name, _, is_check), w in zip(columns, widths):
                key = f"{name.lower().replace(' ', '_').replace('#', 'no').replace('.', '')}_{page}_{r}"
                if is_check:
                    c.acroForm.checkbox(
                        name=key, tooltip=name, x=x + (w - 13) / 2, y=y + 6, size=13,
                        buttonStyle="check", borderWidth=0.75, borderColor=INK, fillColor=white, textColor=INK, forceBorder=True,
                    )
                else:
                    text_field(c, key, x + 4, y + 3, w - 8, row_h - 6, size=BODY, tooltip=name)
                x += w
        bottom = header_y - 4 - rows * row_h
        x = table_left
        for w in widths[:-1]:
            x += w
            c.line(x, header_y - 4, x, bottom)

        if page == pages - 1:
            promo_panel(c, table_left, margin, table_right - table_left, promo_h, campaign, *promo)
        c.showPage()
    c.save()


# Built around a typical home sale: about 4 to 5 weeks from contract to closing. Anything
# that can happen before a contract goes first, so the contract-to-close weeks stay workable.
MOVING_CHECKLIST = (
    ("Before you're under contract", (
        "Declutter room by room: sell, donate, or toss what you won't move",
        "Start a moving folder for quotes, contracts, receipts, and the inventory",
        "Ask friends for mover recommendations and get a feel for prices",
        "Pack the things you rarely use: seasonal items, books, guest-room decor",
    )),
    ("Right after contract (4 to 5 weeks)", (
        "Ask your agent when keys will be exchanged before you pick a moving day",
        "Get at least three written mover quotes and book one; busy-season dates fill fast",
        "Book time off for moving day and arrange pet or childcare",
        "Order boxes, tape, markers, and labels (about 10 boxes per room is a start)",
        "Measure big furniture and the doorways at the new place",
    )),
    ("3 weeks before", (
        "Number every box as you pack it and add a line to your inventory",
        "Check what your mover's valuation coverage or your insurance pays for damage",
        "Request school and medical records",
        "Reserve elevators or parking at both homes if the building needs it",
        "Tell your HOA or landlord your move-out date, and ask about deposits",
    )),
    ("Utilities and services", (
        "Set up electricity, gas, water, and trash at the new home 2 to 3 weeks out",
        "Book internet installation early; the first open date can be weeks away",
        "Stop service at the old home the day after you move out, not before",
        "Transfer or cancel lawn care, pest control, pool, alarm, and deliveries",
        "Start homeowners or renters insurance on the day you get the keys",
    )),
    ("2 weeks before", (
        "File a change of address with the post office",
        "Update your address with your bank, employer, insurance, and subscriptions",
        "Pack room by room, labeling each box with its room at the new home",
        "Refill prescriptions",
        "Take apart furniture and bag and label the screws and hardware",
    )),
    ("Moving week", (
        "Reconfirm the movers' arrival time and the new address",
        "Pack an Open First box: sheets, towels, toilet paper, tools, chargers, snacks",
        "Pack a suitcase with clothes and toiletries for the first few days",
        "Eat down the freezer and pantry, and return anything you've borrowed",
        "Defrost and clean the fridge and freezer a day before",
    )),
    ("Documents to carry, not pack", (
        "Closing or lease papers, and the keys, garage remotes, and alarm codes",
        "IDs, passports, birth certificates, and Social Security cards",
        "Insurance policies, vehicle titles, and school and medical records",
        "The mover's contract, estimate, and your box inventory",
        "Valuables and medicine",
    )),
    ("Moving day", (
        "Walk the movers through and point out anything fragile",
        "Count the boxes onto the truck against your inventory",
        "Check closets, cabinets, the attic, and the garage before you leave",
        "Photograph meter readings and the empty rooms",
    )),
    ("After the move", (
        "Count boxes off the truck and note damage on the paperwork before signing",
        "Unpack the Open First box, then the kitchen and bedrooms",
        "Update your driver's license and car registration (deadlines vary by state)",
        "Report any loss or damage to the mover quickly and keep the photos",
    )),
)
CHECKLIST_SUBTITLE = "A week-by-week plan from contract to your first week in the new home."


# The band behind an agent's logo. Recoloring someone's logo isn't ours to do, so the band
# changes instead; agent_kit.pick_band chooses a default from the logo itself.
BANDS = {
    "black": {"fill": "#1f2328", "text": "#ffffff", "soft": "#dfe1e5", "edge": None},
    "white": {"fill": "#ffffff", "text": "#161718", "soft": "#45474c", "edge": "#8a857d"},
    "brown": {"fill": "#6f3f10", "text": "#ffffff", "soft": "#f4e8d8", "edge": None},
}


def band_colors(brand):
    return {k: v and HexColor(v) for k, v in BANDS[brand.get("band") or "black"].items()}


def fill_band(c, x, y, w, h, band):
    c.setFillColor(band["fill"])
    if band["edge"]:
        c.setStrokeColor(band["edge"])
        c.setLineWidth(0.8)
    c.roundRect(x, y, w, h, 8, stroke=1 if band["edge"] else 0, fill=1)


def draw_photo(c, path, x, y, h, ratio, radius):
    """A headshot cropped to width/height `ratio`, keeping the top so faces survive the crop."""
    from PIL import ImageOps

    photo = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    pw, ph = photo.size
    if pw / ph > ratio:
        crop = ph * ratio
        photo = photo.crop((int((pw - crop) / 2), 0, int((pw + crop) / 2), ph))
    else:
        photo = photo.crop((0, 0, pw, int(pw / ratio)))
    photo.thumbnail((240, 360))
    w = h * ratio
    c.saveState()
    clip = c.beginPath()
    clip.roundRect(x, y, w, h, radius)
    c.clipPath(clip, stroke=0, fill=0)
    c.drawImage(ImageReader(photo), x, y, w, h)
    c.restoreState()
    return w


PHOTO_RATIO = 0.75


def brand_band(c, page_size, margin, brand):
    """The agent band across the top of page 1: photo, contact lines, logo."""
    page_w, page_h = page_size
    h = 80
    y = page_h - margin - h
    band = band_colors(brand)
    fill_band(c, margin, y, page_w - 2 * margin, h, band)
    x = margin + 10
    if brand.get("headshot"):
        x += draw_photo(c, brand["headshot"], x, y + 8, h - 16, PHOTO_RATIO, 5) + 12
    text_right = page_w - margin - 14
    if brand.get("logo"):
        logo = Image.open(brand["logo"])
        # Square logos get more height and wide ones more width, so both read at a glance.
        scale = min(150 / logo.width, 52 / logo.height)
        lw, lh = logo.width * scale, logo.height * scale
        c.drawImage(ImageReader(logo), page_w - margin - 14 - lw, y + (h - lh) / 2, lw, lh, mask="auto")
        text_right -= lw + 14
    room = text_right - x
    caption(c, "Compliments of", x, y + h - 18, color=band["soft"])
    c.setFillColor(band["text"])
    name, line2 = brand["name"], brand.get("line2", "")
    if brand.get("title"):
        full = f"{name}, {brand['title']}"
        if c.stringWidth(full, "Helvetica-Bold", 12) <= room:
            name = full
        else:
            line2 = f"{brand['title']}, {brand.get('brokerage') or line2}"
    fitted_text(c, name, x, y + h - 36, room, 15, 9, font="Helvetica-Bold")
    c.setFillColor(band["soft"])
    fitted_text(c, line2, x, y + h - 52, room, 11, 9)
    fitted_text(c, brand.get("line3", ""), x, y + h - 67, room, 11, 9)
    if brand.get("url"):
        link_area(c, brand["url"], margin, y, page_w - 2 * margin, h)
    return y - 14


def brand_header(c, page_size, margin, brand):
    """Where the page title starts: below the agent band, or at the margin without one."""
    return brand_band(c, page_size, margin, brand) if brand else page_size[1] - margin


def checklist_doc(path, page_size, title, subtitle, sections, campaign, promo, brand=None, body=BODY, columns=2):
    """Returns the page count. `body=18, columns=1` is the large-print edition (18 pt is the
    size the American Printing House and American Council of the Blind call large print)."""
    scale = body / BODY
    page_w, page_h = page_size
    margin = 0.55 * INCH
    c = canvas.Canvas(str(path), pagesize=page_size)
    c.setTitle(title)
    c.setAuthor(brand["name"] if brand else "Moving Box Tracker")
    col_gap = 20
    col_w = (page_w - 2 * margin - col_gap * (columns - 1)) / columns
    indent = 20 * scale
    text_w = col_w - indent
    line_h = 14 * scale
    item_gap = 5 * scale
    heading_h = 23 * scale
    promo_h = 92
    promo_floor = margin + promo_h + 16

    header_top = brand_header(c, page_size, margin, brand)
    fields_y = page_header(c, page_size, margin, title, subtitle, (("Moving day", 1), ("New address", 2)), top=header_top)

    # Lay sections into two columns, top to bottom, left then right. Every page after the
    # first keeps room for the promo, since any of them may turn out to be the last.
    top = fields_y - 34
    y, col, floor, page = top, 0, margin, 1
    ends = {}

    def advance():
        nonlocal top, y, col, floor, page, ends
        ends[col] = y
        if col < columns - 1:
            y, col = top, col + 1
        else:
            c.showPage()
            page += 1
            top = continued_header(c, page_size, margin, title, page, brand) - 26
            y, col, floor, ends = top, 0, promo_floor, {}

    def column_x():
        return margin + col * (col_w + col_gap)

    def section_heading(heading):
        nonlocal y
        c.setFillColor(WARM_SOFT)
        c.roundRect(column_x(), y - 6 * scale, col_w, 20 * scale, 4, stroke=0, fill=1)
        fitted = fit_size(c, heading, col_w - 14, body, 10.5, "Helvetica-Bold")
        caption(c, heading, column_x() + 7, y, size=fitted, color=WARM_DEEP)
        y -= heading_h

    def box(name, tooltip):
        c.acroForm.checkbox(
            name=name, tooltip=tooltip, x=column_x() + 1, y=y - 2, size=12 * scale, buttonStyle="check",
            borderWidth=0.9, borderColor=INK, fillColor=white, textColor=INK, forceBorder=True,
        )

    index = 0
    for heading, tasks in sections:
        wrapped = [simpleSplit(task, "Helvetica", body, text_w) for task in tasks]
        height = heading_h + sum(len(lines) * line_h + item_gap for lines in wrapped)
        while y - height + line_h < floor:
            advance()
        section_heading(heading)
        for task, lines in zip(tasks, wrapped):
            box(f"task_{index}", task)
            c.setFillColor(INK)
            c.setFont("Helvetica", body)
            for i, line in enumerate(lines):
                c.drawString(column_x() + indent, y - i * line_h, line)
            y -= len(lines) * line_h + item_gap
            index += 1
        y -= 11
    ends[col] = y

    # Blank, fillable rows for the reader's own tasks in whatever room each column has left.
    own_h = 23 * scale
    own = 0
    for col in range(columns):
        y = ends.get(col, top)
        if y - heading_h - 2 * own_h < promo_floor:
            continue
        section_heading("Your own tasks" if own == 0 else "Notes and phone numbers")
        tasks = own == 0
        inset = indent if tasks else 0
        while y - 4 > promo_floor:
            if tasks:
                box(f"own_check_{own}", "Done")
            c.setStrokeColor(RULE)
            c.setLineWidth(0.7)
            c.line(column_x() + inset, y - 4, column_x() + col_w, y - 4)
            text_field(c, f"own_{own}", column_x() + inset, y - 3, col_w - inset, 17 * scale, size=body,
                       tooltip="Your own task" if tasks else "Note")
            y -= own_h
            own += 1

    promo_panel(c, margin, margin, page_w - 2 * margin, promo_h, campaign, *promo)
    c.showPage()
    c.save()
    return page


BOX_PROMO = (
    "Rather search than scroll through a list?",
    (
        "Moving Box Tracker for iPhone prints a scannable QR label for every box",
        "and finds any packed item in seconds. Free to use, no subscription.",
    ),
)
ITEM_PROMO = (
    "Keep this list on your phone instead",
    (
        "Moving Box Tracker for iPhone lists what's in every box, with photos,",
        "and finds any item by search or by scanning the box's QR label.",
    ),
)
CHECKLIST_PROMO = (
    "Know what's in every box when you get there",
    (
        "Moving Box Tracker for iPhone prints a QR label for every box. Scan it to",
        "see what's inside, or search to find which box the coffee maker is in.",
    ),
)


def wrapped_text(c, text, x, y, width, font="Helvetica", size=9.5, leading=12, color=INK):
    """Draw wrapped text and return the next baseline below it."""
    c.setFillColor(color)
    c.setFont(font, size)
    lines = simpleSplit(text, font, size, width)
    for line in lines:
        c.drawString(x, y, line)
        y -= leading
    return y


def guide_step(c, number, title, body, x, y, width):
    c.setFillColor(WARM_SOFT)
    c.roundRect(x, y - 14, 24, 24, 7, stroke=0, fill=1)
    c.setFillColor(WARM_DEEP)
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(x + 12, y - 6, str(number))
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(x + 33, y, title)
    return wrapped_text(c, body, x + 33, y - 14, width - 33, size=BODY, leading=13.5) - 6


def guide_heading(c, text, x, y):
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(x, y, text)


def guide_cards(c, cards, x, top, width, fill="#f7f6f3"):
    """A row of equal cards, as tall as the longest text needs. Returns the bottom edge."""
    gap, pad = 10, 10
    card_w = (width - gap * (len(cards) - 1)) / len(cards)
    longest = max(len(simpleSplit(body, "Helvetica", BODY, card_w - 2 * pad)) for _, body in cards)
    card_h = 32 + longest * 13.5
    for i, (title, body) in enumerate(cards):
        cx = x + i * (card_w + gap)
        c.setFillColor(HexColor(fill))
        c.setStrokeColor(OUTLINE)
        c.setLineWidth(0.6)
        c.roundRect(cx, top - card_h, card_w, card_h, 9, stroke=1, fill=1)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(cx + pad, top - 17, title)
        wrapped_text(c, body, cx + pad, top - 32, card_w - 2 * pad, size=BODY, leading=13.5)
    return top - card_h


def brand_badge(c, x, y, w, h, brand):
    """A compact agent card for sheets with no room for the full band."""
    band = band_colors(brand)
    fill_band(c, x, y, w, h, band)
    tx = x + 9
    if brand.get("headshot"):
        tx = x + 6 + draw_photo(c, brand["headshot"], x + 6, y + 6, h - 12, PHOTO_RATIO, 4) + 8
    room = x + w - 8 - tx
    caption(c, "Shared by", tx, y + h - 15, size=9, color=band["soft"])
    c.setFillColor(band["text"])
    names, badge_lines = [brand["name"]], list(brand.get("badge_lines", ()))
    if c.stringWidth(brand["name"], "Helvetica-Bold", 10) > room:
        # A long name takes the brokerage's line; the phone number always stays.
        names = simpleSplit(brand["name"].replace("-", "- "), "Helvetica-Bold", 10, room)[:2]
        names = [line.replace("- ", "-") for line in names]
        badge_lines = badge_lines[-1:]
    for i, line in enumerate(names):
        fitted_text(c, line, tx, y + h - 29 - i * 12, room, 12 if len(names) == 1 else 10, 9, font="Helvetica-Bold")
    c.setFillColor(band["soft"])
    for i, line in enumerate(badge_lines):
        fitted_text(c, line, tx, y + h - 43 - (len(names) - 1 + i) * 12, room, SMALL, 9)
    if brand.get("url"):
        link_area(c, brand["url"], x, y, w, h)


def organization_guide(path, brand=None, campaign="pdf-organizing-guide"):
    """Two-page partner handout: useful by itself, with a restrained app CTA."""
    page_w, page_h = letter
    margin = 36
    width = page_w - 2 * margin
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setTitle("The Calm Moving Box System")
    c.setAuthor(brand["name"] if brand else "Moving Box Tracker")
    c.setSubject("A free guide to labeling, inventorying, moving, and unpacking boxes")

    def footer(page):
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.line(margin, 31, page_w - margin, 31)
        credit = f"Free guide from Moving Box Tracker, {SITE_URL}"
        if brand:
            credit = brand.get("footer", brand["name"])
        c.setFillColor(MUTED)
        fitted_text(c, credit, margin, 19, width - 60, 9.5, 9)
        c.setFont("Helvetica", 9.5)
        c.drawRightString(page_w - margin, 19, f"{page} of 2")

    # Page 1: the repeatable packing and labeling system.
    badge_w = 196
    title_w = width - (badge_w + 14 if brand else 0)
    c.setFillColor(INK)
    size = fit_size(c, "The Calm Moving Box System", title_w, 26, 18, "Helvetica-Bold")
    c.setFont("Helvetica-Bold", size)
    c.drawString(margin, page_h - 60, "The Calm Moving Box System")
    wrapped_text(c, "Label, track, and unpack without opening every box.", margin, page_h - 79, title_w, size=BODY, leading=14, color=MUTED)
    if brand:
        brand_badge(c, page_w - margin - badge_w, page_h - 98, badge_w, 68, brand)

    # Four rules summary, two by two so each stays on one line.
    box_h = 72
    box_y = page_h - 112 - box_h
    c.setFillColor(WARM_SOFT)
    c.roundRect(margin, box_y, width, box_h, 12, stroke=0, fill=1)
    rules = (
        ("One number", "Number boxes in one sequence."),
        ("One destination", "Use the room in the new home."),
        ("Useful contents", "List what you may need to find."),
        ("Visible labels", "Mark the top and at least one side."),
    )
    for i, (title, body) in enumerate(rules):
        x = margin + 14 + (i % 2) * (width / 2)
        y = box_y + box_h - 18 - (i // 2) * 32
        caption(c, title, x, y, size=12, color=WARM_DEEP)
        c.setFillColor(INK)
        c.setFont("Helvetica", BODY)
        c.drawString(x, y - 13, body)

    y = box_y - 24
    guide_heading(c, "Before the first box", margin, y)
    y = guide_cards(c, (
        ("Name destinations", "Use clear names for the rooms in the new home, such as Bedroom: Sam or Office."),
        ("Pick room colors", "A color helps people sort quickly. Write the room name too, so color is never the only clue."),
        ("Keep tools together", "Put labels, thick markers, tape, and your inventory in one portable packing station."),
    ), margin, y - 9, width)

    # Box example plus workflow.
    y -= 25
    guide_heading(c, "For every box", margin, y)
    example_w, example_h = 206, 210
    example_top = y - 12
    ex, ey = margin, example_top - example_h
    c.setStrokeColor(RULE)
    c.setFillColor(white)
    c.setLineWidth(0.8)
    c.roundRect(ex, ey, example_w, example_h, 12, stroke=1, fill=1)
    c.setFillColor(WARM_SOFT)
    c.roundRect(ex + 10, example_top - 62, example_w - 20, 52, 8, stroke=0, fill=1)
    caption(c, "Room", ex + 19, example_top - 26, color=WARM_DEEP)
    caption(c, "Box #", ex + example_w - 60, example_top - 26, color=WARM_DEEP)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(ex + 19, example_top - 49, "KITCHEN")
    c.drawRightString(ex + example_w - 19, example_top - 49, "014")
    caption(c, "Contents", ex + 19, example_top - 79)
    c.setStrokeColor(RULE)
    for i, line in enumerate(("Coffee maker", "Mugs and filters", "Tea kettle")):
        ly = example_top - 97 - i * 19
        c.setFillColor(INK)
        c.setFont("Helvetica", BODY)
        c.drawString(ex + 19, ly, line)
        c.line(ex + 19, ly - 4, ex + example_w - 19, ly - 4)
    for i, (_, label, _, color) in enumerate(HANDLING_FLAGS):
        ly = example_top - 160 - i * 17
        c.setStrokeColor(color)
        c.setLineWidth(1)
        c.rect(ex + 19, ly - 1, 10, 10, stroke=1, fill=0)
        caption(c, label.upper(), ex + 36, ly, size=11, color=color)

    sx = ex + example_w + 18
    sy = example_top - 9
    for number, title, body in (
        (1, "Pack one room at a time", "Mixed-room boxes are harder to unload and find later."),
        (2, "Record before you seal", "Write the box number, room, and three to six useful contents while the box is open."),
        (3, "Flag only what matters", "Mark Fragile, This Side Up, or Open First only when it's true."),
        (4, "Label top and side", "A top label helps while carrying. A side label stays visible in a stack."),
        (5, "Add it to the master list", "The number connects the box to your paper list or searchable inventory."),
    ):
        sy = guide_step(c, number, title, body, sx, sy, page_w - margin - sx)

    y = min(ey, sy) - 21
    guide_heading(c, "Pack safely", margin, y)
    guide_cards(c, (
        ("Heavy goes small", "Books, canned goods, and tools go in small boxes. Pillows and linens go in large ones."),
        ("Nothing rattles", "Fill gaps and cushion breakables. The lid should close without force or bowing."),
        ("Lift before sealing", "If you can't lift the box comfortably, make it lighter. Aim for 50 lb or less."),
    ), margin, y - 9, width)
    footer(1)
    c.showPage()

    # Page 2: moving day, arrival, and the optional app workflow.
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(margin, page_h - 54, "Move it. Find it. Unpack it.")

    panel_top, panel_h, gap = page_h - 70, 108, 12
    panel_w = (width - gap) / 2
    panels = (
        ("Make one Open First box", ("Bedding and towels", "Toilet paper and soap", "Chargers and basic tools", "Coffee, snacks, and pet supplies")),
        ("Carry these with you", ("Medication and keys", "IDs and important documents", "Jewelry and irreplaceable items", "A change of clothes and toiletries")),
    )
    for i, (title, items) in enumerate(panels):
        x = margin + i * (panel_w + gap)
        c.setFillColor(WARM_SOFT if i == 0 else HexColor("#f7f6f3"))
        c.setStrokeColor(OUTLINE)
        c.setLineWidth(0.6)
        c.roundRect(x, panel_top - panel_h, panel_w, panel_h, 12, stroke=1, fill=1)
        caption(c, title, x + 14, panel_top - 20, size=13, color=INK)
        for j, item in enumerate(items):
            iy = panel_top - 40 - j * 18
            c.setStrokeColor(INK)
            c.setLineWidth(0.9)
            c.rect(x + 14, iy - 1, 10, 10, stroke=1, fill=0)
            c.setFillColor(INK)
            c.setFont("Helvetica", BODY)
            c.drawString(x + 31, iy, item)

    # Mini moving-day inventory table.
    y = panel_top - panel_h - 25
    guide_heading(c, "Count boxes onto the truck and off again", margin, y)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", BODY)
    c.drawString(margin, y - 15, "A missing box is easiest to find while the movers are still there.")
    table_top = y - 23
    cols = (("Box #", 48, False), ("Room", 116, False), ("Key contents", None, False), ("Loaded", 52, True), ("Arrived", 54, True))
    widths = [w or width - sum(cw or 0 for _, cw, _ in cols) for _, w, _ in cols]
    c.setFillColor(WARM_SOFT)
    c.rect(margin, table_top - 20, width, 20, stroke=0, fill=1)
    x = margin
    for (name, _, _), w in zip(cols, widths):
        caption(c, name, x + 5, table_top - 13.5, color=WARM_DEEP)
        x += w
    row_h, rows = 24, 8
    c.setStrokeColor(RULE)
    c.setLineWidth(0.7)
    for r in range(rows):
        ry = table_top - 20 - (r + 1) * row_h
        c.line(margin, ry, page_w - margin, ry)
        x = margin
        for (name, _, is_check), w in zip(cols, widths):
            key = f"guide_{name.lower().replace(' ', '_').replace('#', 'no')}_{r}"
            if is_check:
                c.acroForm.checkbox(
                    name=key, tooltip=name, x=x + (w - 13) / 2, y=ry + 5.5, size=13,
                    buttonStyle="check", borderWidth=0.9, borderColor=INK,
                    fillColor=white, textColor=INK, forceBorder=True,
                )
            else:
                text_field(c, key, x + 4, ry + 3, w - 8, row_h - 6, size=BODY, tooltip=name)
            x += w
    table_bottom = table_top - 20 - rows * row_h
    x = margin
    for w in widths[:-1]:
        x += w
        c.line(x, table_top - 20, x, table_bottom)

    y = table_bottom - 25
    guide_heading(c, "At the new home", margin, y)
    guide_cards(c, (
        ("Mark the doors", "Put the room name or color on each doorway so helpers can unload without asking."),
        ("Check boxes off", "Tick off each number and photograph damage before you sign the delivery papers."),
        ("Unpack in order", "Start with Open First, then bedrooms and the kitchen. Leave the rest for later."),
    ), margin, y - 9, width)

    # Restrained app panel.
    promo_y, promo_h = 56, 104
    c.setFillColor(HexColor("#17191c"))
    c.roundRect(margin, promo_y, width, promo_h, 13, stroke=0, fill=1)
    qr_size = 82
    guide_link = app_store_link(campaign)
    qr_x = page_w - margin - qr_size - 12
    # A QR code needs a light border to scan from a dark panel.
    c.setFillColor(white)
    c.roundRect(qr_x - 4, promo_y + 7, qr_size + 8, qr_size + 8, 5, stroke=0, fill=1)
    c.drawImage(qr_image(guide_link), qr_x, promo_y + 11, qr_size, qr_size)
    link_area(c, guide_link, margin, promo_y, width, promo_h)
    tx = margin + 14
    if ICON.exists():
        icon = Image.open(ICON).convert("RGB")
        icon.thumbnail((144, 144))
        c.drawImage(ImageReader(icon), tx, promo_y + promo_h - 44, 32, 32, mask="auto")
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(tx + 42, promo_y + promo_h - 33, "Prefer a searchable inventory?")
    wrapped_text(c, "Moving Box Tracker for iPhone prints a QR label for every box. Scan one to see what's inside, or search for any item.",
                 tx, promo_y + 42, qr_x - tx - 18, size=BODY, leading=13, color=white)
    caption(c, "Scan or tap for the App Store. Free for unlimited boxes.", tx, promo_y + 12, size=10.5, color=HexColor("#e4aa68"))

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 9)
    c.drawString(margin, 40, "Common guidance reviewed from U-Haul, Lowe's, Move.org, Allied Van Lines, and Mayflower.")
    footer(2)
    c.showPage()
    c.save()


BOX_COLUMNS = (("Box #", 48, False), ("Room", 110, False), ("Contents", None, False), ("Packed", 46, True), ("Arrived", 48, True))
ITEM_COLUMNS = (("Room", 82, False), ("Item", None, False), ("Qty", 34, False), ("Box #", 44, False), ("Condition", 78, False), ("Value", 56, False))
PCS_COLUMNS = (
    ("Item", None, False), ("Box #", 42, False), ("Mover tag #", 68, False), ("Condition", 68, False),
    ("Value", 52, False), ("Pro-gear", 52, True), ("Photo", 42, True),
)


def write_previews(paths, dest=PREVIEWS):
    import pypdfium2 as pdfium

    dest.mkdir(parents=True, exist_ok=True)
    for path in paths:
        pdf = pdfium.PdfDocument(str(path))
        pdf.init_forms()  # so checkbox outlines render
        page = pdf[0]
        image = page.render(scale=900 / page.get_height()).to_pil().convert("RGB")
        image.save(dest / (path.stem + ".jpg"), quality=82, optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    written = []

    def out(name):
        written.append(OUT / name)
        return OUT / name

    label_sheet(out("moving-box-labels-avery-5164.pdf"), AVERY_5164, "Moving Box Labels – Avery 5164 / 8164", cut_lines=False)
    label_sheet(out("moving-box-labels-avery-5168.pdf"), AVERY_5168, "Moving Box Labels – Avery 5168 / 8168", cut_lines=False)
    label_sheet(out("moving-box-labels-letter.pdf"), PLAIN_LETTER, "Moving Box Labels – Letter paper", cut_lines=True)
    label_sheet(out("moving-box-labels-a4.pdf"), PLAIN_A4, "Moving Box Labels – A4 paper", cut_lines=True)

    handling_sheet(out("moving-box-handling-labels-avery-5164.pdf"), AVERY_5164, "Fragile, This Side Up, Open First – Avery 5164 / 8164", cut_lines=False)
    handling_sheet(out("moving-box-handling-labels-letter.pdf"), AVERY_5164, "Fragile, This Side Up, Open First – Letter paper", cut_lines=True)

    box_subtitle = "Number every box, note its room and contents, and tick it off as it's packed and as it arrives."
    box_fields = (("Move", 250), ("Moving day", 150), ("Page", 70))
    for name, size in (("letter", letter), ("a4", A4)):
        table_sheet(out(f"moving-box-inventory-checklist-{name}.pdf"), size, "Moving Box Inventory", box_subtitle,
                    box_fields, BOX_COLUMNS, "pdf-box-checklist", BOX_PROMO)

    item_subtitle = "List what you own room by room: what it is, how many, which box it's in, its condition, and a rough value."
    for name, size in (("letter", letter), ("a4", A4)):
        table_sheet(out(f"moving-inventory-list-{name}.pdf"), size, "Moving Inventory List", item_subtitle,
                    (("Name", 3), ("Moving day", 2), ("Page", 1)), ITEM_COLUMNS, "pdf-inventory-list", ITEM_PROMO, pages=2)

    checklist_subtitle = CHECKLIST_SUBTITLE
    for name, size in (("letter", letter), ("a4", A4)):
        checklist_doc(out(f"moving-checklist-{name}.pdf"), size, "Moving Checklist", checklist_subtitle,
                      MOVING_CHECKLIST, "pdf-moving-checklist", CHECKLIST_PROMO)
    checklist_doc(out("moving-checklist-large-print.pdf"), letter, "Moving Checklist", checklist_subtitle,
                  MOVING_CHECKLIST, "pdf-moving-checklist", CHECKLIST_PROMO, body=18, columns=1)

    pcs_subtitle = "Your own record of what you own, matched to the movers' tag numbers. Keep it with your orders."
    table_sheet(out("pcs-move-inventory-letter.pdf"), letter, "PCS Move Inventory", pcs_subtitle,
                (("Name", 3), ("Pickup date", 2), ("Shipment", 2), ("Page", 1)), PCS_COLUMNS, "pdf-pcs-inventory", ITEM_PROMO, pages=2)

    organization_guide(out("moving-box-organization-guide.pdf"))

    print(f"Wrote {len(written)} printables to {OUT}")
    if "--previews" in sys.argv:
        write_previews(written)
        print(f"Wrote previews to {PREVIEWS}")


if __name__ == "__main__":
    main()
