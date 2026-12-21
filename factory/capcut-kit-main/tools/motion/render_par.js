// Parallel version of the skill's render.js (same engine, same frames, same sfx.json).
//   node render_par.js <shots_r.json> <outdir> <width> [workers=8] [--mp4] [--crf 18] [--times "1.2,4.5"] [--range a-b]
// The engine.html + fonts must sit next to shots_r.json (ymi.py new <dir>); paths in the shots are relative to it.
// RP_GPU=1: let Chrome composite on the GPU (+20% fps); default is CPU only (the GPU may be busy with other jobs).
// Frames 0..round(duration*30)-1 are split into <workers> contiguous ranges, one headless Chrome per range.
// JPEG mode (default): <outdir>/f_%05d.jpg + sfx.json (exactly like render.js).
// --mp4: no JPEGs; every worker pipes its frames into its own libx264 encoder, the chunks are joined (-c copy).
//   meta.pieces = [[t0, t1, "name"], ...] (seconds, relative) -> one <outdir>/<name>.mp4 per piece; frames outside
//   all pieces are never rendered. Without meta.pieces: one piece = whole duration -> <outdir>/<block dir name>.mp4.
const fs = require('fs'), path = require('path'), os = require('os'), cp = require('child_process'), { pathToFileURL } = require('url');
const TOOLS = process.env.YMI_TOOLS || path.join(os.homedir(), '.youtube-motion-intro');
let chromium;
try { ({ chromium } = require(path.join(TOOLS, 'node_modules', 'playwright'))); } catch (e) { ({ chromium } = require('playwright')); }

const argv = process.argv.slice(2), flags = {}, pos = [];
for (let i = 0; i < argv.length; i++) {
  if (argv[i].startsWith('--')) { const k = argv[i].slice(2); if (k === 'mp4') flags.mp4 = true; else flags[k] = argv[++i]; }
  else pos.push(argv[i]);
}
const [sj, out, width = 854, workersArg] = pos;
const W = +width, H = Math.round(W * 9 / 16 / 2) * 2, scale = W / 1920, FPS = 30;
const NW = Math.max(1, +(workersArg || flags.workers || 8));
const ROOT = path.dirname(path.resolve(sj));
const QUAL = +(process.env.JPEG_Q || (W > 1000 ? 92 : 82));

function chromePath() {
  const c = [process.env.CHROME_PATH || ''];
  for (const b of [process.env.PROGRAMFILES || 'C:\\Program Files', process.env['PROGRAMFILES(X86)'] || 'C:\\Program Files (x86)', process.env.LOCALAPPDATA || ''])
    c.push(path.join(b, 'Google', 'Chrome', 'Application', 'chrome.exe'));
  c.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome');
  return c.find(p => p && fs.existsSync(p)) || '';
}

async function openPage(data, style) {
  const opts = { headless: true, args: ['--allow-file-access-from-files', '--disable-web-security', ...(process.env.RP_GPU ? [] : ['--disable-gpu']), '--hide-scrollbars', '--mute-audio',
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
    '--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling', '--disable-ipc-flooding-protection'] };
  const cpth = chromePath(); if (cpth) opts.executablePath = cpth;
  const b = await chromium.launch(opts);
  const p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  // same grain texture in every worker (the engine uses Math.random once in setup)
  await p.addInitScript(() => { let s = 12345; Math.random = () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; }; });
  await p.goto(pathToFileURL(path.join(ROOT, 'engine.html')).href);
  if (style) await p.addStyleTag({ content: style });
  await p.evaluate(async () => { await Promise.all(['500 30px PM', '600 30px PM', '700 30px IN'].map(f => document.fonts.load(f, 'АБВ abc 123'))); await document.fonts.ready; });
  await p.evaluate(([d, s]) => window.setup(d, s), [data, scale]);
  await p.waitForTimeout(150);
  const cdp = await p.context().newCDPSession(p);
  return { b, p, cdp };
}

async function shot(w) {
  const r = await w.cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: QUAL, optimizeForSpeed: true });
  return Buffer.from(r.data, 'base64');
}

function recycle(p) {   // Georgi's rule: never hard delete -> Recycle Bin
  if (process.platform !== 'win32') return fs.rmSync(p, { recursive: true, force: true });
  const w = path.resolve(p).replace(/'/g, "''");
  cp.execFileSync('powershell', ['-NoProfile', '-Command', `Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory('${w}','OnlyErrorDialogs','SendToRecycleBin')`]);
}

function ffmpegChunk(file, crf) {
  return cp.spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-preset', process.env.X264_PRESET || 'veryfast', '-crf', String(crf), '-pix_fmt', 'yuv420p', '-threads', '3', '-r', String(FPS), file],
    { stdio: ['pipe', 'ignore', 'inherit'] });
}

function accentStyle(meta) {
  // optional per-video look (meta.look from compact.py): accent colour, paper tone, chapter-card gradient
  const L = meta.look || {}; let s = '';
  if (L.acc) s += `:root{--acc:${L.acc}}`;
  if (L.paper) s += `#bg.light{background:${L.paper}}`;
  if (L.deep) s += `#bg.blue{background:radial-gradient(ellipse at 50% 40%,${L.deep[0]} 0%,${L.deep[1]} 70%,${L.deep[2]} 100%)}`;
  return s;
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const data = JSON.parse(fs.readFileSync(sj, 'utf8'));
  const dur = data.meta.duration, total = Math.round(dur * FPS), style = accentStyle(data.meta);
  const T0 = Date.now();
  if (flags.times) {   // test frames, like render.js "times"
    const w = await openPage(data, style);
    for (const t of flags.times.split(',').map(Number)) {
      await w.p.evaluate(t => window.render(t), t);
      fs.writeFileSync(path.join(out, `t_${t.toFixed(2)}.jpg`), await shot(w));
    }
    await w.b.close(); return;
  }
  const pieces = (data.meta.pieces && data.meta.pieces.length ? data.meta.pieces : [[0, dur, path.basename(ROOT)]])
    .map(([a, b, n]) => [Math.round(a * FPS), Math.min(total, Math.round(b * FPS)), n])
    .map(([a, b, n]) => { if (!flags.range) return [a, b, n]; const [ra, rb] = flags.range.split('-').map(x => Math.round(+x * FPS)); return [Math.max(a, ra), Math.min(b, rb), n]; })
    .filter(p => p[1] > p[0]);
  const nfr = pieces.reduce((s, p) => s + p[1] - p[0], 0);
  // split every piece into contiguous jobs so that all workers get about the same number of frames
  const per = Math.ceil(nfr / NW), jobs = [];
  for (const [a, b, name] of pieces) {
    const k = Math.max(1, Math.round((b - a) / per));
    for (let j = 0; j < k; j++) jobs.push({ a: a + Math.floor((b - a) * j / k), b: a + Math.floor((b - a) * (j + 1) / k), name, part: j });
  }
  jobs.sort((x, y) => (y.b - y.a) - (x.b - x.a));
  const tmp = path.resolve(out, '_chunks'); if (flags.mp4) fs.mkdirSync(tmp, { recursive: true });
  let done = 0, sfxWritten = false;
  const queue = jobs.slice();
  async function worker(id) {
    let w = null;
    while (queue.length) {
      const job = queue.shift();
      if (!w) w = await openPage(data, style);
      if (!sfxWritten) { sfxWritten = true; fs.writeFileSync(path.join(out, 'sfx.json'), JSON.stringify(await w.p.evaluate(() => window.SFX))); }
      let enc = null, encDone = null;
      if (flags.mp4) { job.file = path.join(tmp, `${job.name}_${String(job.part).padStart(3, '0')}.mp4`); enc = ffmpegChunk(job.file, flags.crf || 18);
        encDone = new Promise((res, rej) => enc.on('close', c => c ? rej(new Error('ffmpeg ' + c)) : res())); }
      for (let i = job.a; i < job.b; i++) {
        await w.p.evaluate(t => window.render(t), i / FPS);
        const buf = await shot(w);
        if (enc) { if (!enc.stdin.write(buf)) await new Promise(r => enc.stdin.once('drain', r)); }
        else fs.writeFileSync(path.join(out, `f_${String(i).padStart(5, '0')}.jpg`), buf);
        if (++done % 300 === 0) console.log(`${done}/${nfr} frames, ${((Date.now() - T0) / 1000).toFixed(0)} s, ${(done / ((Date.now() - T0) / 1000)).toFixed(1)} fps`);
      }
      if (enc) { enc.stdin.end(); await encDone; }
    }
    if (w) await w.b.close();
  }
  await Promise.all([...Array(Math.min(NW, jobs.length)).keys()].map(worker));
  if (flags.mp4) {
    for (const [, , name] of pieces) {
      const parts = jobs.filter(j => j.name === name).sort((x, y) => x.part - y.part);
      const lst = path.join(tmp, name + '.txt');
      fs.writeFileSync(lst, parts.map(j => `file '${j.file.replace(/\\/g, '/')}'`).join('\n'));
      cp.execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', '-movflags', '+faststart', path.join(out, name + '.mp4')]);
    }
    recycle(tmp);
  }
  const s = (Date.now() - T0) / 1000;
  console.log(`render_par: ${nfr} frames at ${W}px, ${NW} workers, ${s.toFixed(1)} s, ${(nfr / s).toFixed(1)} fps${flags.mp4 ? ' (mp4)' : ''}`);
})().catch(e => { console.error(e); process.exit(1); });
