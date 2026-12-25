'use strict';
// Local HTML only. The contract contains data, never browser code or launch flags.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');

const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const keys = obj => Object.keys(obj).sort().join(',');
const fit = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;
const text = s => typeof s === 'string' && s.trim().length && s.length <= 512;
const css = s => text(s) && !/>>|:\/\/|javascript:|data:|[\x00-\x1f]/i.test(s);
const url = 'https://prototype.invalid/';
const result = {automated: 'not-run', visualReview: 'pending', boxes: [], captures: []};

function read(file, limit) {
  const stat = fs.lstatSync(file);
  assert(stat.isFile() && stat.size > 0 && stat.size <= limit, 'Invalid input file');
  return fs.readFileSync(file);
}

function validateContract(c, png) {
  assert.equal(keys(c), 'branches,htmlSha256,layout,referenceSha256,viewports');
  assert.equal(c.htmlSha256, result.htmlSha256, 'HTML version mismatch');
  assert.equal(c.referenceSha256, result.referenceSha256, 'Reference version mismatch');
  assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', 'Expected reference PNG');
  const w = png.readUInt32BE(16), h = png.readUInt32BE(20);
  assert(w && h && w <= 32768 && h <= 32768, 'Invalid PNG size');
  assert(Array.isArray(c.viewports) && fit(c.viewports.length, 2, 6));
  for (const v of c.viewports) {
    assert(Array.isArray(v) && v.length === 2 && fit(v[0], 320, 4096) && fit(v[1], 320, 4096));
  }
  assert(c.viewports[0][0] >= 960 && c.viewports.some(v => v[0] <= 480), 'Desktop and phone required');
  assert(Array.isArray(c.layout) && fit(c.layout.length, 1, 50));
  for (const row of c.layout) {
    assert.equal(keys(row), 'box,selector,tolerance');
    assert(css(row.selector) && fit(row.tolerance, 0, Math.min(96, w * .05)));
    assert(Array.isArray(row.box) && row.box.length === 4 && row.box.every(Number.isFinite));
    const [x,y,width,height] = row.box;
    assert(x >= 0 && y >= 0 && x < w && y < h && width > 0 && height > 0 && width <= w);
  }
  assert(Array.isArray(c.branches) && fit(c.branches.length, 2, 32));
  const starts = new Set();
  for (const steps of c.branches) {
    assert(Array.isArray(steps) && fit(steps.length, 2, 40) && steps[0].click && !steps.at(-1).click);
    starts.add(steps[0].click);
    for (const s of steps) {
      assert(['click','visible','absent','includes,text','equals,text','equals,value'].includes(keys(s)));
      assert(css(s.click ?? s.visible ?? s.absent ?? s.text ?? s.value), 'Invalid CSS selector');
      if (s.text || s.value) assert(text(s.includes ?? s.equals), 'Expected nonempty assertion');
    }
  }
  assert(starts.size >= 2, 'Need two distinct entry points');
  return w;
}

async function checkPage(browser, html, c, view, branch, refWidth) {
  const [width, height] = c.viewports[view];
  const context = await browser.newContext({viewport: {width, height}, offline: true,
    serviceWorkers: 'block', acceptDownloads: false});
  const page = await context.newPage();
  const errors = [];
  page.setDefaultTimeout(3000);
  page.on('pageerror', () => errors.push('Page script error'));
  page.on('popup', popup => { errors.push('Popup blocked'); popup.close().catch(() => {}); });
  page.on('dialog', dialog => { errors.push('Dialog blocked'); dialog.dismiss().catch(() => {}); });
  page.on('console', msg => { if (msg.type() === 'error') errors.push('Browser console error'); });
  const policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; " +
    "img-src data:; font-src data:; base-uri 'none'; form-action 'none'; frame-src 'none'";
  let served = false;
  await context.route('**/*', route => {
    const req = route.request();
    if (!served && req.url() === url && req.isNavigationRequest() && req.frame() === page.mainFrame()) {
      served = true;
      return route.fulfill({contentType: 'text/html; charset=utf-8', body: html,
        headers: {'Content-Security-Policy': policy}});
    }
    errors.push('Unexpected request');
    return route.abort();
  });
  const find = selector => page.locator('css=' + selector);
  const checkFrame = async () => {
    assert.equal(page.url(), url, 'Unexpected navigation');
    const ok = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1 &&
      document.body && document.body.getBoundingClientRect().height > 0);
    assert(ok, 'Empty page or horizontal overflow');
    assert(!errors.length, errors[0]);
  };
  try {
    await page.goto(url);
    await checkFrame();
    if (branch < 0) {
      const first = c.branches.map(b => b[0].click);
      const nodes = await Promise.all(first.map(s => find(s).elementHandle()));
      const distinct = await page.evaluate(elements => new Set(elements).size >= 2, nodes);
      assert(distinct, 'Entry points resolve to one element');
      if (view === 0) {
        for (const row of c.layout) {
          const box = await find(row.selector).boundingBox();
          assert(box && box.width && box.height && box.x >= -1 && box.x + box.width <= width + 1);
          const actual = [box.x,box.y,box.width,box.height].map(n => Math.round(n * refWidth / width));
          result.boxes.push({...row, actual});
          assert(actual.every((n,i) => Math.abs(n - row.box[i]) <= row.tolerance), 'Layout mismatch: ' + row.selector);
        }
      }
    } else {
      // An unchanged label beside an inert button is not a transition.
      let changesState = false;
      for (const s of c.branches[branch]) {
        if (s.click) continue;
        const el = find(s.visible ?? s.absent ?? s.text ?? s.value);
        const shown = await el.count() === 1 && await el.isVisible();
        if (s.absent ? shown : !shown) changesState = true;
        else if (s.text || s.value) {
          const value = s.value ? await el.inputValue() : (await el.innerText()).trim();
          if (s.includes ? !value.includes(s.includes) : value !== s.equals) changesState = true;
        }
      }
      assert(changesState, 'Branch must demonstrate an observable state change');
      for (const [i,s] of c.branches[branch].entries()) {
        result.step = i + 1;
        const el = find(s.click ?? s.visible ?? s.absent ?? s.text ?? s.value);
        if (s.absent) await el.waitFor({state: 'hidden'});
        else if (s.click) await el.click();
        else {
          await el.waitFor({state: 'visible'});
          const box = await el.boundingBox();
          assert(box && box.width > 0 && box.height > 0 && box.x >= -1 && box.x + box.width <= width + 1,
                 'Assertion target clipped horizontally');
          if (s.text || s.value) {
            const actual = s.value ? await el.inputValue() : (await el.innerText()).trim();
            assert(s.includes ? actual.includes(s.includes) : actual === s.equals, 'Content mismatch');
          }
        }
        await checkFrame();
      }
    }
    assert(await page.evaluate(() => [...document.querySelectorAll('body *')].some(el => {
      const b = el.getBoundingClientRect();
      return b.width >= 24 && b.height >= 12 && b.bottom > 0 && b.top < innerHeight &&
        b.right > 0 && b.left < innerWidth && el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
        (el.matches('img,svg,canvas,input') || [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
    })), 'No visible page content');
    const file = 'view-' + (view+1) + (branch < 0 ? '-start' : '-branch-' + (branch+1)) + '.png';
    const image = await page.screenshot({fullPage:true, animations:'disabled'});
    await checkFrame();
    fs.writeFileSync(path.join(out, file), image, {flag: 'wx'});
    result.captures.push({file, width, height, branch: branch+1, sha256:sha(image)});
  } finally {
    await context.close();
  }
}

const [pageFile, referenceFile, contractFile, out] = process.argv.slice(2);
let created = false;
async function main() {
  assert(process.argv.length === 6, 'Expected page.html reference.png contract.json OUTPUT_DIR|--validate');
  if (out !== '--validate') {
    fs.mkdirSync(out, {mode:0o700});
    created = true;
  }
  const html = read(pageFile, 32 << 20), png = read(referenceFile, 32 << 20), raw = read(contractFile, 256 << 10);
  Object.assign(result, {htmlSha256:sha(html), referenceSha256:sha(png), contractSha256:sha(raw)});
  const c = JSON.parse(raw);
  const refWidth = validateContract(c, png);
  if (!created) return;
  let playwright;
  try { playwright = require('playwright'); } catch { playwright = require('@playwright/test'); }
  const browser = await playwright.chromium.launch({headless:true, executablePath:process.env.MITAWA_CHROMIUM,
    args:['--disable-background-networking','--disable-extensions','--disable-dns-prefetch']});
  try {
    for (let view = 0; view < c.viewports.length; view++) {
      for (let branch = -1; branch < c.branches.length; branch++) {
        Object.assign(result, {view:view+1, branch:branch+1, step:0});
        await checkPage(browser, html, c, view, branch, refWidth);
      }
    }
    delete result.view;
    delete result.branch;
    delete result.step;
    result.automated = 'pass';
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  result.automated = 'fail';
  result.error = error.message.slice(0,500);
  process.exitCode = 1;
}).finally(() => {
  const json = JSON.stringify(result, null, 2);
  if (created) fs.writeFileSync(path.join(out,'result.json'), json, {flag:'wx'});
  console.log(json);
});
