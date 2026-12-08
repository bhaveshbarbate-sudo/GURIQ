// One-off: crop GURIQ illustration assets from the reference PDF render.
// Source: pdf_page_1_4x.png (2448x3168, 4x render of GURIQ-UI Referance.pdf page 1).
// Run: node frontend/scripts/extract-assets.mjs
import sharp from "sharp";
import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

const SRC = "C:/Users/bhave/GURIQ/pdf_page_1_4x.png";
const OUT = "public/assets";
const __dirname = dirname(fileURLToPath(import.meta.url));

// Crops are {left, top, width, height} in the 2448x3168 space.
// `out` = output width in px; height is computed to preserve aspect.
const CROPS = [
  // Full hero right panel: elf character + mountains + crystal + clouds (includes the character).
  { name: "hero-landscape", left: 1620, top: 150, width: 790, height: 760, out: 1200 },
  // Nova character portrait (the girl) for "Meet Nova" + Nova page.
  { name: "nova-portrait", left: 620, top: 1470, width: 670, height: 550, out: 900 },
  // Small climber thumbnail in the "The Guriq Solution" card.
  { name: "challenge-climber", left: 690, top: 470, width: 330, height: 400, out: 700 },
  // Wide forest band for header / sidebar background strips.
  { name: "section-landscape", left: 300, top: 1330, width: 1860, height: 310, out: 1600 },
  // Final CTA mountains + lone figure for the landing CTA + journey card.
  { name: "journey-landscape", left: 300, top: 2540, width: 1860, height: 240, out: 1600 },
];

mkdirSync(`${__dirname}/../${OUT}`, { recursive: true });

for (const c of CROPS) {
  const h = Math.round((c.out * c.height) / c.width);
  const outPath = `${__dirname}/../${OUT}/${c.name}.png`;
  await sharp(SRC)
    .extract({ left: c.left, top: c.top, width: c.width, height: c.height })
    .resize(c.out, h)
    .png()
    .toFile(outPath);
  console.log(`saved ${c.name}.png  (${c.width}x${c.height} -> ${c.out}x${h})`);
}
console.log("done");
