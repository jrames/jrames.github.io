// Runs the Python kit generator off the main thread, so the form stays responsive.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const PACKAGES = ["reportlab==5.2.0", "qrcode==8.3.1"];
let python;

const setup = (async () => {
  python = await loadPyodide();
  await python.loadPackage(["pillow", "charset-normalizer", "micropip"]);
  // deps=False: reportlab asks for a newer Pillow than Pyodide ships, for features unused here.
  await python.pyimport("micropip").install.callKwargs(PACKAGES, { deps: false });
  const files = {
    "/site/_tools/box_tracker_printables.py": "generator/box_tracker_printables.py",
    "/site/_tools/agent_kit.py": "generator/agent_kit.py",
    "/site/_tools/agent_page.html": "generator/agent_page.html.txt",
    "/site/box-tracker/assets/app/app-icon.png": "generator/app-icon.png",
  };
  python.FS.mkdirTree("/site/_tools");
  python.FS.mkdirTree("/site/box-tracker/assets/app");
  await Promise.all(Object.entries(files).map(async ([path, source]) => {
    const response = await fetch(source);
    if (!response.ok) throw new Error(`Could not load ${source}`);
    python.FS.writeFile(path, new Uint8Array(await response.arrayBuffer()));
  }));
  python.runPython(`
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, "/site/_tools")
import agent_kit

def logo_report():
    return json.dumps(agent_kit.check_logo("/tmp/logo-check.png"))

def build(config):
    out = Path("/tmp/kit")
    shutil.rmtree(out, ignore_errors=True)
    brand, pages = agent_kit.build_kit(json.loads(config), out)
    return json.dumps({"slug": brand["slug"], "band": brand["band"], "campaigns": [brand["pdf_campaign"], brand["web_campaign"]],
                       "pages": pages, "files": sorted(p.name for p in out.iterdir())})
`);
  return { bands: JSON.parse(python.runPython("json.dumps(agent_kit.sheets.BANDS)")) };
})();

const actions = {
  ready: () => setup,
  checkLogo({ logo }) {
    python.FS.writeFile("/tmp/logo-check.png", logo);
    return JSON.parse(python.runPython("logo_report()"));
  },
  build({ config, headshot, logo }) {
    const input = { ...config };
    for (const [key, bytes] of Object.entries({ headshot, logo })) {
      delete input[key];
      if (!bytes) continue;
      python.FS.writeFile(`/tmp/${key}-upload.png`, bytes);
      input[key] = `/tmp/${key}-upload.png`;
    }
    const result = JSON.parse(python.globals.get("build")(JSON.stringify(input)));
    result.files = result.files.map((name) => ({ name, bytes: python.FS.readFile(`/tmp/kit/${name}`) }));
    return result;
  },
};

self.onmessage = async ({ data: { id, action, payload } }) => {
  try {
    await setup;
    self.postMessage({ id, result: await actions[action](payload ?? {}) });
  } catch (error) {
    // Python tracebacks end with "ValueError: message"; the message is what a person needs.
    const last = String(error.message || error).trim().split("\n").pop();
    self.postMessage({ id, error: last.replace(/^\w*Error: /, "") });
  }
};
