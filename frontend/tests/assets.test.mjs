import { readFileSync } from "fs";
import * as path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const names = [
  "hero-landscape",
  "nova-portrait",
  "challenge-climber",
  "section-landscape",
  "journey-landscape",
];

let failed = false;
for (const n of names) {
  const p = path.join(__dirname, "..", "public", "assets", `${n}.png`);
  const buf = readFileSync(p);
  if (buf.length < 5000) {
    console.error(`${n}.png too small (${buf.length} bytes)`);
    failed = true;
  } else {
    console.log(`${n}.png ok (${buf.length} bytes)`);
  }
}
if (failed) process.exit(1);
console.log("asset check ok");
