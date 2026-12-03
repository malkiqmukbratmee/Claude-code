// Screenshot of a news article with the headline in view. Run via:  python ymi.py snap <url> <out.png>
const fs = require('fs'), path = require('path'), os = require('os');
const TOOLS = process.env.YMI_TOOLS || path.join(os.homedir(), '.youtube-motion-intro');
let chromium;
try { ({ chromium } = require(path.join(TOOLS, 'node_modules', 'playwright'))); } catch (e) { ({ chromium } = require('playwright')); }
(async () => {
  const [url, out] = process.argv.slice(2);
  const opts = { headless: true };
  if (process.env.CHROME_PATH && fs.existsSync(process.env.CHROME_PATH)) opts.executablePath = process.env.CHROME_PATH;
  const b = await chromium.launch(opts);
  const p = await b.newPage({ viewport: { width: 1280, height: 1600 }, deviceScaleFactor: 1,
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36' });
  try { await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 }); } catch (e) { console.log('goto', e.message); }
  await p.waitForTimeout(3500);
  for (const sel of ['button:has-text("Приемам")', 'button:has-text("Съгласен")', 'button:has-text("Приеми")', 'button:has-text("Разбрах")',
                     'button:has-text("Accept")', 'button:has-text("AGREE")', '#onetrust-accept-btn-handler', '.fc-cta-consent']) {
    try { const el = await p.$(sel); if (el) { await el.click({ timeout: 1500 }); await p.waitForTimeout(600); } } catch (e) {}
  }
  const y = await p.evaluate(() => { const h = document.querySelector('h1'); if (!h) return 0; const r = h.getBoundingClientRect(); return Math.max(0, r.top + window.scrollY - 160); });
  await p.evaluate(y => window.scrollTo(0, y), y);
  await p.waitForTimeout(1200);
  await p.screenshot({ path: out });
  console.log('ok', out, 'h1 at', y);
  await b.close();
})();
