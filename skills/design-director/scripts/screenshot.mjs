#!/usr/bin/env node
// Visual QA helper for the design-director skill.
// Usage: node <skill-dir>/scripts/screenshot.mjs <url | file.html> [outDir=.scratch/design-qa] [--mobile]
// Captures 1440 desktop by default; --mobile adds 375. Installs Playwright/Chromium when missing.
/* global process, console, document, window -- Node script; page.evaluate callbacks run in the browser */
import { execSync } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

/** Walks up from startDir to find the nearest package.json, falling back to startDir. */
function findProjectRoot(startDir) {
  let dir = resolve(startDir);
  while (true) {
    if (existsSync(join(dir, 'package.json'))) return dir;
    const parent = dirname(dir);
    if (parent === dir) return resolve(startDir);
    dir = parent;
  }
}

/** Picks the project's package manager commands for installing Playwright/Chromium. */
function detectPmCommands(root) {
  if (existsSync(join(root, 'pnpm-lock.yaml'))) {
    return {
      addPlaywright: 'pnpm add -D -E playwright',
      installBrowser: 'pnpm exec playwright install chromium',
    };
  }
  if (existsSync(join(root, 'yarn.lock'))) {
    return {
      addPlaywright: 'yarn add -D -E playwright',
      installBrowser: 'yarn playwright install chromium',
    };
  }
  return {
    addPlaywright: 'npm install --save-dev --save-exact playwright',
    installBrowser: 'npx playwright install chromium',
  };
}

const projectRoot = findProjectRoot(process.cwd());
const requireFromProject = createRequire(join(projectRoot, 'package.json'));
const pm = detectPmCommands(projectRoot);

const args = process.argv.slice(2);
const mobile = args.includes('--mobile');
const [target, outDir = join(projectRoot, '.scratch/design-qa')] = args.filter(
  (a) => !a.startsWith('--'),
);
if (!target) {
  console.error('Usage: node screenshot.mjs <url | file.html> [outDir] [--mobile]');
  process.exit(1);
}
const url = /^(https?|file):\/\//.test(target) ? target : pathToFileURL(resolve(target)).href;
mkdirSync(outDir, { recursive: true });

/** Runs a command in the project root, streaming its output. */
function run(command) {
  console.log(`> ${command}`);
  execSync(command, { cwd: projectRoot, stdio: 'inherit' });
}

/** Loads Playwright from the target project; installs it as a devDependency if missing. */
function loadPlaywright() {
  try {
    return requireFromProject('playwright');
  } catch {
    if (!existsSync(join(projectRoot, 'package.json'))) {
      throw new Error(
        `Playwright not found and no package.json in ${projectRoot}. Run from a frontend project root or install playwright.`,
      );
    }
    console.log('Playwright not found, installing...');
    run(pm.addPlaywright);
    run(pm.installBrowser);
    return requireFromProject('playwright');
  }
}

/** Launches Chromium; if the browser binary is missing, installs it and retries once. */
async function launchBrowser(chromium) {
  try {
    return await chromium.launch();
  } catch (error) {
    if (!/Executable doesn't exist|playwright install/i.test(String(error))) throw error;
    console.log('Chromium not found, installing...');
    run(pm.installBrowser);
    return chromium.launch();
  }
}

const viewports = [{ name: 'desktop', width: 1440, height: 900, scale: 1 }];
if (mobile) viewports.push({ name: 'mobile', width: 375, height: 812, scale: 2, isMobile: true });

const { chromium } = loadPlaywright();
const issues = [];
const browser = await launchBrowser(chromium);
try {
  for (const vp of viewports) {
    const ctx = await browser.newContext({
      viewport: { width: vp.width, height: vp.height },
      deviceScaleFactor: vp.scale,
      isMobile: !!vp.isMobile,
      hasTouch: !!vp.isMobile,
    });
    const page = await ctx.newPage();
    page.on(
      'console',
      (m) => m.type() === 'error' && issues.push(`[${vp.name}] console: ${m.text()}`),
    );
    page.on('pageerror', (e) => issues.push(`[${vp.name}] pageerror: ${e.message}`));
    page.on('requestfailed', (r) => issues.push(`[${vp.name}] failed request: ${r.url()}`));

    await page.goto(url, { waitUntil: 'networkidle', timeout: 45000 });
    await page.evaluate(() => document.fonts && document.fonts.ready);
    await page.waitForTimeout(800); // let entrance animations settle

    const report = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      scrolls: document.documentElement.scrollHeight > window.innerHeight + 1,
      smallTargets: [...document.querySelectorAll('a,button,input,select,[role=button]')].filter(
        (el) => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && r.height > 0 && (r.height < 32 || r.width < 32);
        },
      ).length,
    }));

    const shots = [`${vp.name}.png`];
    await page.screenshot({ path: join(outDir, shots[0]) });
    if (report.scrolls) {
      shots.push(`${vp.name}-full.png`);
      await page.screenshot({ path: join(outDir, shots[1]), fullPage: true });
    }

    if (report.overflow) issues.push(`[${vp.name}] horizontal overflow (page wider than viewport)`);
    if (vp.isMobile && report.smallTargets)
      issues.push(`[${vp.name}] ${report.smallTargets} interactive elements smaller than 32px`);
    console.log(`✓ ${vp.name} ${vp.width}px → ${shots.map((s) => join(outDir, s)).join(', ')}`);
    await ctx.close();
  }
} finally {
  await browser.close();
}

if (issues.length) {
  console.log('\nIssues to review:');
  for (const i of new Set(issues)) console.log('  - ' + i);
} else {
  console.log(
    '\nNo technical issues found. Now open the PNGs and review them against references/checklist.md.',
  );
}
