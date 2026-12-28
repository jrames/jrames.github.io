import * as pdfjs from "https://cdn.jsdelivr.net/npm/pdfjs-dist@6.5.438/build/pdf.min.mjs";
import { formatPhone } from "./phone.js";

// Browsers only start a worker from this site, so wrap the CDN one in a tiny local script.
const PDF_WORKER = "https://cdn.jsdelivr.net/npm/pdfjs-dist@6.5.438/build/pdf.worker.min.mjs";
pdfjs.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([`import "${PDF_WORKER}";`], { type: "text/javascript" }));
const pdfWorker = new pdfjs.PDFWorker(); // shared, so eleven sheets don't start eleven workers

const $ = (selector, root = document) => root.querySelector(selector);
const form = $("#form");
const field = (name) => form.elements[name];
const TEXT_FIELDS = ["name", "title", "brokerage", "city", "cell", "office", "website", "slug", "program"];
const SHEET_NAMES = {
  "moving-checklist": "Moving checklist",
  "moving-checklist-large-print": "Checklist, large print",
  "moving-box-organization-guide": "Organization guide",
  "moving-box-inventory-checklist": "Box inventory",
  "moving-inventory-list": "Inventory list",
  "moving-box-labels-letter": "Labels, plain paper",
  "moving-box-labels-avery-5164": "Labels, Avery 5164",
  "moving-box-labels-avery-5168": "Labels, Avery 5168",
  "moving-box-handling-labels-letter": "Fragile labels, plain paper",
  "moving-box-handling-labels-avery-5164": "Fragile labels, Avery 5164",
  "pcs-move-inventory": "PCS inventory",
};

let images = { headshot: null, logo: null }; // { bytes, url }
let bands = {};
let logoReport = null;
let bandChosen = false;
let slugEdited = false;
let editing = null; // slug of the saved kit in the form
let current = null; // kit shown in the result panel
let busy = false;
let dirty = false; // the form has changes the saved draft doesn't

// --- Generator ------------------------------------------------------------------------

const worker = new Worker("kit-worker.js", { type: "module" });
const waiting = new Map();
let nextId = 0;
worker.onmessage = ({ data }) => {
  const { resolve, reject } = waiting.get(data.id);
  waiting.delete(data.id);
  data.error ? reject(new Error(data.error)) : resolve(data.result);
};
worker.onerror = () => {
  for (const { reject } of waiting.values()) reject(new Error("The generator couldn't load. Check your connection and reload the page."));
  waiting.clear();
};
const generator = (action, payload) => new Promise((resolve, reject) => {
  waiting.set(++nextId, { resolve, reject });
  worker.postMessage({ id: nextId, action, payload });
});

async function api(path, options = {}) {
  const response = await fetch(`/api/${path}`, { ...options, headers: { "X-Kit-Admin": "1", ...options.headers } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || "Something went wrong. Reload the page and try again.");
  return body;
}

function setStatus(text, bad = false) {
  $("#status").textContent = text;
  $("#status").classList.toggle("bad", bad);
}

function setBusy(value) {
  busy = value;
  for (const button of document.querySelectorAll("#create, #new-kit, .kits button")) button.disabled = value;
  updatePublish();
}

/** Publishing sends the saved draft, so it waits until the form's changes are in that draft. */
function updatePublish() {
  $("#publish").disabled = busy || dirty || !$("#approved").checked;
  $("#dirty-note").hidden = !dirty;
}

function setDirty(value) {
  dirty = value && Boolean(editing);
  updatePublish();
}

// --- Images ---------------------------------------------------------------------------

/** Any format the browser can show (HEIC on Safari, WebP, SVG) becomes a PNG for Python. */
async function toPng(blob, limit = 1400) {
  const source = URL.createObjectURL(blob);
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    const w = image.naturalWidth || 900, h = image.naturalHeight || 600;
    const vector = blob.type.includes("svg");
    const scale = vector ? limit / Math.max(w, h) : Math.min(1, limit / Math.max(w, h));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  } catch {
    throw new Error("This browser can't open that image. Try a PNG or JPG.");
  } finally {
    URL.revokeObjectURL(source);
  }
}

async function setImage(kind, blob) {
  const box = $(`[data-image=${kind}]`);
  const message = $(".message", box);
  message.classList.remove("bad");
  if (images[kind]) URL.revokeObjectURL(images[kind].url);
  images[kind] = null;
  if (kind === "logo") logoReport = null;
  if (blob) {
    const png = await toPng(blob);
    images[kind] = { bytes: new Uint8Array(await png.arrayBuffer()), url: URL.createObjectURL(png) };
  }
  const thumb = $(".thumb", box);
  thumb.replaceChildren(images[kind] ? Object.assign(new Image(), { src: images[kind].url, alt: "" })
    : Object.assign(document.createElement("span"), { textContent: kind === "logo" ? "Logo" : "Photo" }));
  message.textContent = "";
  if (kind === "logo" && images.logo) {
    message.textContent = "Checking the logo…";
    const checked = images.logo;
    const report = await generator("checkLogo", { logo: checked.bytes });
    if (images.logo !== checked) return; // a newer logo replaced this one
    logoReport = report;
    message.textContent = "";
    if (!bandChosen) field("band").value = report.band;
  }
  drawBanner();
}

for (const box of document.querySelectorAll(".image-field")) {
  const kind = box.dataset.image;
  const message = $(".message", box);
  const attempt = async (work) => {
    try {
      await work();
    } catch (error) {
      message.textContent = error.message;
      message.classList.add("bad");
    }
  };
  $("input[type=file]", box).addEventListener("change", ({ target }) => {
    if (target.files[0]) attempt(() => setImage(kind, target.files[0]).finally(() => setDirty(true)));
  });
  const link = $(".link-row input", box);
  const useLink = () => attempt(async () => {
    if (!link.value.trim()) return;
    message.classList.remove("bad");
    message.textContent = "Getting the image…";
    const response = await fetch(`/api/image?url=${encodeURIComponent(link.value.trim())}`);
    if (!response.ok) throw new Error((await response.json()).error);
    await setImage(kind, await response.blob()).finally(() => setDirty(true));
    $("input[type=file]", box).value = "";
  });
  $(".use-link", box).addEventListener("click", useLink);
  link.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    useLink();
  });
}

// --- Form -----------------------------------------------------------------------------

const slugify = (text) => text.normalize("NFKD").replace(/[\u0300-\u036f'’]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

function drawBanner() {
  const name = field("band").value;
  const band = bands[name] || { fill: "#1f2328", text: "#ffffff", soft: "#dfe1e5", edge: null };
  const banner = $("#banner");
  Object.assign(banner.style, { background: band.fill, color: band.soft, borderColor: band.edge || band.fill });
  const text = document.createElement("div");
  const who = document.createElement("b");
  who.style.color = band.text;
  who.textContent = [field("name").value || "Agent name", field("title").value].filter(Boolean).join(", ");
  text.append("Compliments of", who, [field("brokerage").value || "Brokerage", field("city").value].filter(Boolean).join(" · "));
  const parts = [text];
  if (images.headshot) parts.unshift(Object.assign(new Image(), { src: images.headshot.url, className: "photo" }));
  if (images.logo) parts.push(Object.assign(new Image(), { src: images.logo.url, className: "logo" }));
  banner.replaceChildren(...parts);

  const warning = logoReport?.warnings[name];
  const note = $("#band-note");
  note.classList.toggle("bad", Boolean(warning));
  note.textContent = warning || (logoReport && !bandChosen ? "Chosen to suit the logo. You can change it." : "");
}

form.addEventListener("input", ({ target }) => {
  target.removeAttribute("aria-invalid");
  if (target.name === "slug") slugEdited = Boolean(target.value);
  if (target.name === "name" && !slugEdited && !editing) field("slug").value = slugify(target.value);
  if (target.name === "band") bandChosen = true;
  // Typing an image link changes nothing until the image is loaded.
  if (target.name) setDirty(true);
  drawBanner();
});

for (const name of ["cell", "office"]) {
  field(name).addEventListener("change", ({ target }) => {
    target.value = formatPhone(target.value);
    drawBanner();
  });
}

function resetForm() {
  form.reset();
  editing = null;
  setDirty(false);
  slugEdited = bandChosen = false;
  logoReport = null;
  field("slug").readOnly = false;
  for (const kind of ["headshot", "logo"]) setImage(kind, null);
  $("#form-title").textContent = "Create an agent's moving kit";
  $("#create").textContent = "Create draft";
  $("#result").hidden = true;
  current = null;
  setStatus("");
}
$("#new-kit").addEventListener("click", () => {
  resetForm();
  field("name").focus();
});

function readConfig() {
  const config = Object.fromEntries(TEXT_FIELDS.map((name) => [name, field(name).value.trim()]));
  config.slug = slugify(config.slug || config.name);
  field("slug").value = config.slug;
  config.band = field("band").value;
  const missing = ["name", "brokerage"].filter((name) => !config[name]);
  for (const name of missing) field(name).setAttribute("aria-invalid", "true");
  if (missing.length) {
    field(missing[0]).focus();
    throw new Error("Add the agent's name and brokerage.");
  }
  if (config.slug.length > 60) throw new Error("Shorten the page address to 60 characters or fewer.");
  return config;
}

async function pagePicture(bytes) {
  const task = pdfjs.getDocument({ data: bytes.slice(), worker: pdfWorker });
  const pdf = await task.promise;
  const page = await pdf.getPage(1);
  const viewport = page.getViewport({ scale: 900 / page.getViewport({ scale: 1 }).height });
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(viewport.width);
  canvas.height = Math.round(viewport.height);
  // "print" draws straight through instead of waiting for screen refreshes, which browsers
  // slow down for windows in the background.
  await page.render({ canvas, viewport, background: "white", intent: "print" }).promise;
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.84));
  await task.destroy();
  return blob;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  setBusy(true);
  try {
    const config = readConfig();
    setStatus("Making the sheets…");
    const kit = await generator("build", { config, headshot: images.headshot?.bytes, logo: images.logo?.bytes });
    const body = new FormData();
    body.set("config", JSON.stringify({ ...config, band: kit.band }));
    if (editing === kit.slug) body.set("replace", "1");
    for (const { name, bytes } of kit.files) body.append("files", new File([bytes], name));
    const pdfs = kit.files.filter(({ name }) => name.endsWith(".pdf"));
    setStatus("Making previews…");
    const pictures = await Promise.all(pdfs.map(({ bytes }) => pagePicture(bytes)));
    pictures.forEach((picture, index) => body.append("files", new File([picture], pdfs[index].name.replace(".pdf", ".jpg"))));
    setStatus("Saving the draft…");
    const saved = await api(`kits/${kit.slug}`, { method: "PUT", body });
    beginEditing(saved.kit);
    setDirty(false);
    showKit(saved.kit);
    setStatus("Draft saved.");
    await loadKits();
    $("#result-title").focus();
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    setBusy(false);
  }
});

function beginEditing(kit) {
  editing = kit.slug;
  field("slug").value = kit.slug;
  // The address may already be printed or shared, so a saved kit keeps it.
  field("slug").readOnly = true;
  $("#form-title").textContent = `Edit ${kit.config.name}'s kit`;
  $("#create").textContent = "Update draft";
}

// --- Result and list ------------------------------------------------------------------

function showKit(kit) {
  current = kit;
  const base = `/preview/${kit.slug}/`;
  const version = `?v=${encodeURIComponent(kit.updatedAt)}`;
  $("#result").hidden = false;
  $("#result-title").textContent = `${kit.config.name}'s kit`;
  $("#result-state").textContent = !kit.publishedAt ? "Draft. Only signed-in admins can see it."
    : kit.hasUnpublishedChanges ? "Published. The changes below aren't live yet." : "Published. Anyone with the link can see it.";
  $("#live-row").hidden = !kit.publishedAt;
  if (kit.publishedAt) {
    $("#live-link").href = kit.liveUrl;
    $("#live-link").textContent = kit.liveUrl;
  }
  $("#publish-box").hidden = Boolean(kit.publishedAt) && !kit.hasUnpublishedChanges;
  $("#publish").textContent = kit.publishedAt ? "Publish changes" : "Publish";
  $("#approved").checked = false;
  updatePublish();
  $("#preview").src = base + version;
  $("#open-preview").href = base;
  $("#sheets").replaceChildren(...Object.entries(SHEET_NAMES).filter(([id]) => kit.files.includes(`${id}.pdf`)).map(([id, label]) => {
    const link = Object.assign(document.createElement("a"), { href: `${base}${id}.pdf${version}`, target: "_blank", rel: "noopener" });
    link.append(Object.assign(new Image(), { src: `${base}${id}.jpg${version}`, alt: "" }), label);
    return link;
  }));
}

$("#approved").addEventListener("change", updatePublish);

$("#publish").addEventListener("click", async () => {
  setBusy(true);
  try {
    const { kit } = await api(`kits/${current.slug}/publish`, { method: "POST", body: JSON.stringify({ approved: $("#approved").checked }) });
    showKit(kit);
    await loadKits();
  } catch (error) {
    $("#result-state").textContent = error.message;
  } finally {
    setBusy(false);
  }
});

$("#copy").addEventListener("click", async ({ target }) => {
  await navigator.clipboard.writeText(current.liveUrl);
  target.textContent = "Copied";
  setTimeout(() => { target.textContent = "Copy link"; }, 1500);
});

async function openKit(kit) {
  resetForm();
  bandChosen = true;
  for (const name of TEXT_FIELDS) field(name).value = kit.config[name] || "";
  field("band").value = kit.config.band;
  beginEditing(kit);
  showKit(kit);
  scrollTo({ top: 0 });
  for (const [kind, file] of [["headshot", "headshot.jpg"], ["logo", "logo.png"]]) {
    if (!kit.files.includes(file)) continue;
    const response = await fetch(`/preview/${kit.slug}/${file}?v=${encodeURIComponent(kit.updatedAt)}`);
    if (!response.ok) throw new Error("The saved images couldn't be loaded. Reload before updating this kit.");
    await setImage(kind, await response.blob());
  }
}

function listButton(label, action, className = "") {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: label, className: `quiet ${className}` });
  button.addEventListener("click", async () => {
    setBusy(true);
    try {
      await action();
    } catch (error) {
      setStatus(error.message, true);
    } finally {
      setBusy(false);
    }
  });
  return button;
}

async function loadKits() {
  const { kits } = await api("kits");
  $("#kits").replaceChildren(...kits.map((kit) => {
    const row = document.createElement("li");
    const who = Object.assign(document.createElement("div"), { className: "who" });
    who.append(Object.assign(document.createElement("strong"), { textContent: kit.config.name }),
      Object.assign(document.createElement("small"), { textContent: [kit.config.brokerage, kit.config.program].filter(Boolean).join(" · ") }));
    const badge = Object.assign(document.createElement("span"), {
      className: `badge ${kit.publishedAt ? "live-badge" : ""}`, textContent: kit.publishedAt ? "Published" : "Draft",
    });
    row.append(who, badge, listButton("Open", () => openKit(kit)));
    if (kit.publishedAt) {
      row.append(listButton("Take offline", async () => {
        if (!confirm(`Take ${kit.config.name}'s page offline? Its link and any printed links to it will stop working.`)) return;
        const result = await api(`kits/${kit.slug}/unpublish`, { method: "POST" });
        if (current?.slug === kit.slug) showKit(result.kit);
        await loadKits();
      }, "danger"));
    } else {
      row.append(listButton("Delete", async () => {
        if (!confirm(`Delete ${kit.config.name}'s draft? This can't be undone.`)) return;
        await api(`kits/${kit.slug}`, { method: "DELETE" });
        if (editing === kit.slug) resetForm();
        await loadKits();
      }, "danger"));
    }
    return row;
  }));
  if (!kits.length) $("#kits").append(Object.assign(document.createElement("li"), { textContent: "No kits yet." }));
}

drawBanner();
loadKits().catch((error) => setStatus(error.message, true));
generator("ready").then((info) => {
  bands = info.bands;
  drawBanner();
  $("#create").disabled = false;
  setStatus("");
}).catch((error) => setStatus(error.message, true));
