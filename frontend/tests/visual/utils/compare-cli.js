#!/usr/bin/env node
const fs = require('fs');
const path = require('path');
const { PNG } = require('pngjs');
const pixelmatch = require('pixelmatch');

const REFERENCE_DIR = path.join(__dirname, '../../../reference-images');
const OUTPUT_DIR = path.join(__dirname, '../../../test-results/visual');
const DIFF_DIR = path.join(OUTPUT_DIR, 'diffs');

function ensureDir(dir) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

function compareImages(actualPath, expectedPath, threshold = 0.1) {
  const actualBuffer = fs.readFileSync(actualPath);
  const expectedBuffer = fs.readFileSync(expectedPath);

  const actual = PNG.sync.read(actualBuffer);
  const expected = PNG.sync.read(expectedBuffer);

  const { width, height } = actual;
  const diff = new PNG({ width, height });

  const diffPixels = pixelmatch(
    actual.data,
    expected.data,
    diff.data,
    width,
    height,
    { threshold }
  );

  const diffPercentage = (diffPixels / (width * height)) * 100;

  const diffName = `diff-${path.basename(actualPath)}`;
  const diffImagePath = path.join(DIFF_DIR, diffName);
  fs.writeFileSync(diffImagePath, PNG.sync.write(diff));

  return {
    match: diffPixels === 0,
    diffPixels,
    diffPercentage,
    diffImagePath,
  };
}

async function main() {
  ensureDir(OUTPUT_DIR);
  ensureDir(DIFF_DIR);

  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.log('Usage: node compare-cli.js <actual.png> <expected.png> [threshold]');
    console.log('Example: node compare-cli.js test-results/visual/page_1.png reference-images/page_1.png 0.1');
    process.exit(1);
  }

  const [actualPath, expectedPath] = args;
  const threshold = parseFloat(args[2]) || 0.1;

  if (!fs.existsSync(actualPath)) {
    console.error(`Actual image not found: ${actualPath}`);
    process.exit(1);
  }
  if (!fs.existsSync(expectedPath)) {
    console.error(`Expected image not found: ${expectedPath}`);
    process.exit(1);
  }

  const result = compareImages(actualPath, expectedPath, threshold);

  console.log('\n=== Visual Comparison Result ===');
  console.log(`Actual:   ${actualPath}`);
  console.log(`Expected: ${expectedPath}`);
  console.log(`Threshold: ${threshold}`);
  console.log(`Diff pixels: ${result.diffPixels}`);
  console.log(`Diff percentage: ${result.diffPercentage.toFixed(2)}%`);
  console.log(`Match: ${result.match ? '✅ PASS' : '❌ FAIL'}`);
  console.log(`Diff image: ${result.diffImagePath}`);

  process.exit(result.match ? 0 : 1);
}

main().catch(err => {
  console.error('Error:', err.message);
  process.exit(1);
});