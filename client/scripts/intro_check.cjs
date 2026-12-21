#!/usr/bin/env node
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright-core');

const repo = path.resolve(__dirname, '..', '..');
const introDir = path.join(repo, 'client', 'Sources', 'YunjianApp', 'Resources', 'Intro');
const introFile = path.join(introDir, 'intro.html');
const evidenceDir = path.join(repo, 'docs', 'evidence');
const chromePath = process.env.CLOUDCUT_CHROMIUM_PATH || path.join(
  repo, '.tools', 'chrome', 'chrome-mac-arm64',
  'Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing'
);
fs.mkdirSync(evidenceDir, { recursive: true });

async function stubBridge(page) {
  await page.addInitScript(() => {
    window.__introMessages = [];
    window.webkit = {
      messageHandlers: {
        cloudcutIntro: {
          postMessage(message) { window.__introMessages.push(message); }
        }
      }
    };
  });
}

async function state(page) {
  return page.evaluate(() => window.__cloudcutIntroState);
}

async function messages(page) {
  return page.evaluate(() => window.__introMessages);
}

async function waitFinished(page) {
  await page.waitForFunction(() => window.__cloudcutIntroState?.finished === true, null, { timeout: 11000 });
}

(async () => {
  assert.ok(fs.existsSync(chromePath), `Chromium missing: ${chromePath}`);
  const browser = await chromium.launch({
    executablePath: chromePath,
    headless: true,
    args: ['--allow-file-access-from-files', '--enable-webgl', '--ignore-gpu-blocklist']
  });
  try {
    // 1. Normal playback: only one full-screen canvas, local resources, auto bridge message, one-shot.
    const context = await browser.newContext({ viewport: { width: 1280, height: 760 } });
    const page = await context.newPage();
    await stubBridge(page);
    const requests = [];
    const consoleErrors = [];
    page.on('request', request => requests.push(request.url()));
    page.on('pageerror', error => consoleErrors.push(error.message));
    await page.goto('file://' + introFile, { waitUntil: 'load' });
    const dom = await page.evaluate(() => ({
      bodyText: document.body.innerText.trim(),
      canvasCount: document.querySelectorAll('canvas').length,
      interactiveCount: document.querySelectorAll('button,a,input,select,textarea,video,img').length,
      canvasVisible: (() => {
        const canvas = document.querySelector('canvas');
        const rect = canvas.getBoundingClientRect();
        return rect.width === innerWidth && rect.height === innerHeight && getComputedStyle(canvas).display !== 'none';
      })(),
      children: Array.from(document.body.children).map(node => node.tagName.toLowerCase())
    }));
    assert.equal(dom.bodyText, '', 'intro must not render text/buttons/cards');
    assert.equal(dom.canvasCount, 1);
    assert.equal(dom.interactiveCount, 0);
    assert.equal(dom.canvasVisible, true);
    assert.deepEqual(dom.children, ['canvas', 'script', 'script']);

    await waitFinished(page);
    const completed = await state(page);
    const completedMessages = await messages(page);
    assert.ok(['completed', 'timer_complete'].includes(completed.reason), `unexpected completion reason ${completed.reason}`);
    assert.ok(completed.elapsedMs >= 7600 && completed.elapsedMs < 9000, `unexpected elapsed ${completed.elapsedMs}`);
    assert.equal(completedMessages.length, 1);
    assert.equal(completedMessages[0].type, 'intro.finished');
    assert.equal(completedMessages[0].reason, completed.reason);
    assert.ok(requests.every(url => url.startsWith('file://')), `non-local request: ${requests.join(', ')}`);
    assert.deepEqual(consoleErrors, []);
    await page.keyboard.press('Escape');
    await page.mouse.click(640, 380);
    await page.waitForTimeout(80);
    assert.equal((await messages(page)).length, 1, 'finished intro must be one-shot');
    assert.equal((await state(page)).reason, completed.reason);
    await context.close();

    // 1b. Deterministic visual evidence at each finalized stage, using the same local resource.
    for (const stage of [
      { elapsed: 1850, name: 'galaxy' },
      { elapsed: 4900, name: 'quantum-core' }
    ]) {
      const stageContext = await browser.newContext({ viewport: { width: 1280, height: 760 } });
      const stagePage = await stageContext.newPage();
      await stubBridge(stagePage);
      await stagePage.goto('file://' + introFile, { waitUntil: 'load' });
      await stagePage.waitForFunction(
        target => (window.__cloudcutIntroState?.elapsedMs || 0) >= target,
        stage.elapsed,
        { timeout: 9000, polling: 25 }
      );
      const image = await stagePage.screenshot({
        path: path.join(evidenceDir, `m0-intro-${stage.name}.png`)
      });
      assert.ok(image.length > 25_000, `${stage.name} screenshot unexpectedly small (${image.length} bytes)`);
      assert.equal((await state(stagePage)).finished, false, `${stage.name} captured after finish`);
      await stageContext.close();
    }

    // 2. Reduced motion: skip immediately with the same single completion message.
    const reducedContext = await browser.newContext({
      viewport: { width: 1280, height: 760 }, reducedMotion: 'reduce'
    });
    const reduced = await reducedContext.newPage();
    await stubBridge(reduced);
    await reduced.goto('file://' + introFile, { waitUntil: 'load' });
    await waitFinished(reduced);
    const reducedState = await state(reduced);
    assert.equal(reducedState.reason, 'reduced_motion');
    assert.ok(reducedState.elapsedMs < 1500, `reduced motion should skip quickly, got ${reducedState.elapsedMs}`);
    assert.equal((await messages(reduced)).length, 1);
    await reducedContext.close();

    // 3. Pointer/Escape skip is local, immediate and idempotent.
    const skipContext = await browser.newContext({ viewport: { width: 1280, height: 760 } });
    const skipPage = await skipContext.newPage();
    await stubBridge(skipPage);
    await skipPage.goto('file://' + introFile, { waitUntil: 'domcontentloaded' });
    await skipPage.mouse.click(640, 380);
    await waitFinished(skipPage);
    const skipped = await state(skipPage);
    assert.equal(skipped.reason, 'pointer_skip');
    assert.ok(skipped.elapsedMs < 2500);
    await skipPage.keyboard.press('Escape');
    assert.equal((await messages(skipPage)).length, 1);
    await skipContext.close();

    // 4. Missing local Three.js: catch goes straight through the same completion bridge.
    const brokenDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cloudcut-intro-broken-'));
    const brokenFile = path.join(brokenDir, 'intro.html');
    fs.copyFileSync(introFile, brokenFile);
    const brokenContext = await browser.newContext({ viewport: { width: 1280, height: 760 } });
    const broken = await brokenContext.newPage();
    await stubBridge(broken);
    await broken.goto('file://' + brokenFile, { waitUntil: 'load' });
    await waitFinished(broken);
    const brokenState = await state(broken);
    assert.equal(brokenState.reason, 'error');
    assert.equal((await messages(broken)).length, 1);
    assert.equal((await messages(broken))[0].reason, 'error');
    await brokenContext.close();
    fs.rmSync(brokenDir, { recursive: true, force: true });

    console.log(JSON.stringify({
      status: 'passed',
      completed,
      reducedMotion: reducedState,
      pointerSkip: skipped,
      missingThreeReason: brokenState.reason,
      localOnlyRequests: requests.every(url => url.startsWith('file://')),
      screenshots: ['docs/evidence/m0-intro-galaxy.png', 'docs/evidence/m0-intro-quantum-core.png']
    }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exit(1);
});
