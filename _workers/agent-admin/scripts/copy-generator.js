// The browser runs the same Python generator as the command line, so ship those files as-is.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../../..");
const out = join(here, "../public/generator");
mkdirSync(out, { recursive: true });
for (const file of [
  "_tools/box_tracker_printables.py",
  "_tools/agent_kit.py",
  "_tools/agent_page.html",
  "box-tracker/assets/app/app-icon.png",
]) {
  // .txt keeps the asset server from treating the page template as a page of its own.
  const name = file.split("/").pop();
  copyFileSync(join(root, file), join(out, name.endsWith(".html") ? `${name}.txt` : name));
}
