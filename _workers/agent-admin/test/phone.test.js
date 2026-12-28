import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import test from "node:test";
import { formatPhone } from "../public/phone.js";

const cases = JSON.parse(readFileSync(new URL("./phone-cases.json", import.meta.url)));

test("US phone numbers get one format and others stay as typed", () => {
  for (const [typed, expected] of cases) assert.equal(formatPhone(typed), expected, typed);
});

test("the kit generator formats phone numbers the same way", () => {
  // Runs only the one function, so the test doesn't need the PDF libraries installed.
  const script = `
import ast, json, re, sys
source = open(sys.argv[1]).read()
node = next(n for n in ast.parse(source).body if getattr(n, "name", "") == "format_phone")
exec(ast.get_source_segment(source, node))
print(json.dumps([format_phone(typed.strip()) for typed, _ in json.load(open(sys.argv[2]))]))`;
  const path = (name) => new URL(name, import.meta.url).pathname;
  const output = execFileSync("python3", ["-c", script, path("../../../_tools/agent_kit.py"), path("./phone-cases.json")]);
  assert.deepEqual(JSON.parse(output), cases.map(([, expected]) => expected));
});
