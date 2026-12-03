// Render a project's shots_r.json to JPEG frames. Run via:  python ymi.py render shots_r.json <outdir> <width> [times]
//   width 854 = 480p test, 1920 = final 1080p. times = "1.2,5,9.8" renders only those moments as t_<sec>.jpg
const fs = require('fs'), path = require('path'), os = require('os'), { pathToFileURL } = require('url');
const TOOLS = process.env.YMI_TOOLS || path.join(os.homedir(), '.youtube-motion-intro');
let chromium;
try { ({ chromium } = require(path.join(TOOLS, 'node_modules', 'playwright'))); } catch (e) { ({ chromium } = require('playwright')); }
(async () => {
  const [sj, out, width = 854, only] = process.argv.slice(2);
  const W = +width, H = Math.round(W * 9 / 16 / 2) * 2, scale = W / 1920;
  fs.mkdirSync(out, { recursive: true });
  const data = JSON.parse(fs.readFileSync(sj, 'utf8'));
  const opts = { headless: true, args: ['--allow-file-access-from-files', '--disable-web-security'] };
  if (process.env.CHROME_PATH && fs.existsSync(process.env.CHROME_PATH)) opts.executablePath = process.env.CHROME_PATH;
  const b = await chromium.launch(opts);
  const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await p.goto(pathToFileURL(path.resolve('engine.html')).href);   // the project's copy (ymi.py new puts it there)
  await p.evaluate(() => document.fonts.ready);
  await p.evaluate(([d, s]) => window.setup(d, s), [data, scale]);
  await p.waitForTimeout(300);
  fs.writeFileSync(path.join(out, 'sfx.json'), JSON.stringify(await p.evaluate(() => window.SFX)));
  const dur = data.meta.duration, fps = 30;
  const times = only ? only.split(',').map(Number) : [...Array(Math.round(dur * fps)).keys()].map(i => i / fps);
  const t0 = Date.now();
  for (let i = 0; i < times.length; i++) {
    await p.evaluate(t => window.render(t), times[i]);
    const name = only ? `t_${times[i].toFixed(2)}.jpg` : `f_${String(i).padStart(5, '0')}.jpg`;
    await p.screenshot({ path: path.join(out, name), type: 'jpeg', quality: W > 1000 ? 92 : 82 });
    if (!only && i % 300 === 0) console.log(i, ((Date.now() - t0) / 1000).toFixed(0) + 's');
  }
  await b.close();
})();
