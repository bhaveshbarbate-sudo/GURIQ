import * as fs from 'fs';
import * as path from 'path';
import { PNG } from 'pngjs';
import pixelmatch from 'pixelmatch';

export interface CompareResult {
  match: boolean;
  diffPixels: number;
  diffPercentage: number;
  diffImagePath?: string;
}

export async function compareImages(
  actualPath: string,
  expectedPath: string,
  outputDir: string,
  threshold = 0.1
): Promise<CompareResult> {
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

  const diffImagePath = path.join(outputDir, `diff-${path.basename(actualPath)}`);
  fs.writeFileSync(diffImagePath, PNG.sync.write(diff));

  return {
    match: diffPixels === 0,
    diffPixels,
    diffPercentage,
    diffImagePath,
  };
}

export function ensureDir(dir: string): void {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

export const REFERENCE_DIR = path.join(__dirname, '../../../reference-images');
export const OUTPUT_DIR = path.join(__dirname, '../../../test-results/visual');
export const DIFF_DIR = path.join(OUTPUT_DIR, 'diffs');

ensureDir(OUTPUT_DIR);
ensureDir(DIFF_DIR);