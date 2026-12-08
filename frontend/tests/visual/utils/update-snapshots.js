#!/usr/bin/env node
const fs = require('fs');
const path = require('path');

const REFERENCE_DIR = path.join(__dirname, '../../../reference-images');
const SNAPSHOT_DIR = path.join(__dirname, '../../.snapshots');

function ensureDir(dir) {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
}

function updateSnapshots() {
  ensureDir(REFERENCE_DIR);
  ensureDir(SNAPSHOT_DIR);

  if (!fs.existsSync(SNAPSHOT_DIR)) {
    console.log('No snapshots directory found');
    return;
  }

  const snapshotFiles = fs.readdirSync(SNAPSHOT_DIR).filter(f => f.endsWith('.png'));
  
  for (const file of snapshotFiles) {
    const src = path.join(SNAPSHOT_DIR, file);
    const dest = path.join(REFERENCE_DIR, file);
    fs.copyFileSync(src, dest);
    console.log(`Updated reference: ${file}`);
  }

  console.log(`\nUpdated ${snapshotFiles.length} reference images from snapshots`);
}

updateSnapshots();
