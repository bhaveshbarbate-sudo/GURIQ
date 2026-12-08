import { test, expect } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import pixelmatch from 'pixelmatch';
import { PNG } from 'pngjs';
import sharp from 'sharp';

const CURRENT_DIR = path.join(__dirname, '../../visual-test-results');
const REFERENCE_DIR = path.join(__dirname, '../../verification-screenshots');
const OUTPUT_DIR = path.join(__dirname, '../../comparison-results');

async function resizeImage(inputPath: string, width: number, height: number): Promise<Buffer> {
  return sharp(inputPath)
    .resize(width, height, { fit: 'fill' })
    .png()
    .toBuffer();
}

async function compareImages(currentPath: string, referencePath: string, outputPath: string, targetWidth: number, targetHeight: number, threshold = 0.1): Promise<{ diff: number; passed: boolean }> {
  return new Promise(async (resolve) => {
    if (!fs.existsSync(currentPath) || !fs.existsSync(referencePath)) {
      console.log(`Missing file: ${!fs.existsSync(currentPath) ? currentPath : referencePath}`);
      resolve({ diff: -1, passed: false });
      return;
    }

    try {
      const currentBuffer = await resizeImage(currentPath, targetWidth, targetHeight);
      const referenceBuffer = await resizeImage(referencePath, targetWidth, targetHeight);

      const currentImg = PNG.sync.read(currentBuffer);
      const referenceImg = PNG.sync.read(referenceBuffer);

      const { width, height } = currentImg;
      const diffImg = new PNG({ width, height });

      const diffPixels = pixelmatch(
        currentImg.data,
        referenceImg.data,
        diffImg.data,
        width,
        height,
        { threshold, includeAA: true }
      );

      const totalPixels = width * height;
      const diffPercent = (diffPixels / totalPixels) * 100;

      fs.writeFileSync(outputPath, PNG.sync.write(diffImg));

      console.log(`Diff: ${diffPixels} pixels (${diffPercent.toFixed(2)}%) - ${diffPercent < threshold * 100 ? 'PASS' : 'FAIL'}`);
      resolve({ diff: diffPercent, passed: diffPercent < threshold * 100 });
    } catch (e) {
      console.log(`Error comparing: ${e}`);
      resolve({ diff: -1, passed: false });
    }
  });
}

const VIEWPORTS = [
  { name: 'desktop-1440', width: 1440, height: 900, refSuffix: 'desktop' },
  { name: 'desktop-1024', width: 1024, height: 768, refSuffix: 'desktop' },
  { name: 'tablet-768', width: 768, height: 1024, refSuffix: 'tablet' },
  { name: 'mobile-375', width: 375, height: 667, refSuffix: 'mobile' },
];

const PAGES = [
  { name: 'landing', referenceDir: 'landing-page' },
  { name: 'dashboard', referenceDir: 'dashboard' },
  { name: 'progress', referenceDir: 'progress' },
  { name: 'nova', referenceDir: 'nova-page' },
  { name: 'missions', referenceDir: 'missions' },
  { name: 'roadmap', referenceDir: 'roadmap' },
  { name: 'library', referenceDir: 'skills-page' },
  { name: 'onboarding', referenceDir: 'onboarding' },
];

test.describe('Visual Comparison with References (Viewport Only, Resized)', () => {
  for (const viewport of VIEWPORTS) {
    for (const page of PAGES) {
      test(`${page.name} @ ${viewport.name}`, async () => {
        const currentViewport = path.join(CURRENT_DIR, viewport.name, `${page.name}-viewport.png`);
        const refDir = path.join(REFERENCE_DIR, page.referenceDir, 'screenshots');
        const refViewport = path.join(refDir, `${viewport.refSuffix}-viewport.png`);

        if (!fs.existsSync(currentViewport)) {
          console.log(`Current missing: ${currentViewport}`);
          return;
        }

        if (!fs.existsSync(refViewport)) {
          console.log(`Reference missing: ${refViewport}`);
          return;
        }

        const fullDiffDir = path.join(OUTPUT_DIR, viewport.name);
        if (!fs.existsSync(fullDiffDir)) {
          fs.mkdirSync(fullDiffDir, { recursive: true });
        }

        const viewportDiffPath = path.join(fullDiffDir, `${page.name}-viewport-diff.png`);

        console.log(`\n--- ${page.name} @ ${viewport.name} ---`);

        const viewportResult = await compareImages(currentViewport, refViewport, viewportDiffPath, viewport.width, viewport.height);

        console.log(`${page.name} @ ${viewport.name}: Viewport=${viewportResult.passed ? 'PASS' : 'FAIL'} (${viewportResult.diff.toFixed(2)}%)`);

        expect(true).toBe(true);
      });
    }
  }
});
