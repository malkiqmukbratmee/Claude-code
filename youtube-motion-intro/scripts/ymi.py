"""youtube-motion-intro command runner — works the same on Windows, macOS and Linux.

  python ymi.py setup                       one-time install of the tools (into ~/.youtube-motion-intro)
  python ymi.py new <project folder>        create a work folder with the engine and fonts
  python ymi.py yt <yt-dlp args...>         yt-dlp (with the JS runtime YouTube needs)
  python ymi.py py <script.py> <args...>    run one of the skill's python scripts with the tools' python
  python ymi.py render <args...>            node render.js <args...>
  python ymi.py snap <url> <out.png>        screenshot of an article page
  python ymi.py where                       print the tool paths

All commands except `setup`/`new` are run from INSIDE the project folder.
"""
import os, sys, subprocess, shutil, json, urllib.request, platform

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, 'scripts')
TOOLS = os.path.join(os.path.expanduser('~'), '.youtube-motion-intro')
WIN = platform.system() == 'Windows'
VENV = os.path.join(TOOLS, 'venv')
VPY = os.path.join(VENV, 'Scripts' if WIN else 'bin', 'python.exe' if WIN else 'python')
VBIN = os.path.join(VENV, 'Scripts' if WIN else 'bin')


def run(cmd, **kw):
    print('>', ' '.join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def need(prog, win_hint, mac_hint):
    if shutil.which(prog):
        return True
    print(f'MISSING: {prog}.  Windows: {win_hint}   macOS: {mac_hint}')
    return False


def deno_path():
    try:
        out = subprocess.run([VPY, '-c', 'import deno;print(deno.find_deno_bin())'], capture_output=True, text=True).stdout.strip()
        if out and os.path.exists(out):
            return out
    except Exception:
        pass
    for name in ('deno.exe', 'deno'):
        p = os.path.join(VBIN, name)
        if os.path.exists(p):
            return p
    return None


def fonts():
    d = os.path.join(SKILL, 'assets', 'fonts'); os.makedirs(d, exist_ok=True)
    fams = {'anton.ttf': 'Anton', 'russo.ttf': 'Russo+One', 'oswald700.ttf': 'Oswald:wght@700',
            'pf900.ttf': 'Playfair+Display:wght@900', 'manrope800.ttf': 'Manrope:wght@800'}
    for fn, fam in fams.items():
        p = os.path.join(d, fn)
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            continue
        css = urllib.request.urlopen(f'https://fonts.googleapis.com/css2?family={fam}').read().decode()
        url = css.split('url(')[1].split(')')[0]
        urllib.request.urlretrieve(url, p); print('font', fn)


def setup():
    ok = need('ffmpeg', 'winget install Gyan.FFmpeg', 'brew install ffmpeg') & \
         need('node', 'winget install OpenJS.NodeJS.LTS', 'brew install node') & \
         need('npm', '(comes with Node.js)', '(comes with node)')
    if not ok:
        sys.exit('Install the missing programs above, open a NEW terminal, and run setup again.')
    os.makedirs(TOOLS, exist_ok=True)
    if not os.path.exists(VPY):
        if shutil.which('uv'):
            run(['uv', 'venv', '-q', '--python', '3.12', VENV])
        else:
            if sys.version_info < (3, 10):
                sys.exit('Python 3.10+ needed (Windows: winget install Python.Python.3.12)')
            run([sys.executable, '-m', 'venv', VENV])
    if shutil.which('uv'):
        run(['uv', 'pip', 'install', '-q', '--python', VPY, 'yt-dlp[default]', 'deno', 'numpy', 'faster-whisper'])
    else:
        run([VPY, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'])
        run([VPY, '-m', 'pip', 'install', '-q', 'yt-dlp[default]', 'deno', 'numpy', 'faster-whisper'])
    pj = os.path.join(TOOLS, 'package.json')
    if not os.path.exists(pj):
        json.dump({'name': 'youtube-motion-intro-tools', 'version': '1.0.0', 'private': True}, open(pj, 'w'))
    npm = shutil.which('npm')
    run([npm, 'install', '--silent', 'playwright@1.49.1'], cwd=TOOLS)
    if not chrome_path():
        run([shutil.which('npx'), 'playwright', 'install', 'chromium'], cwd=TOOLS)
    fonts()
    print('\nOK - tools ready in', TOOLS)
    where()


def chrome_path():
    c = [os.environ.get('CHROME_PATH', '')]
    if WIN:
        for base in (os.environ.get('PROGRAMFILES', r'C:\Program Files'), os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'),
                     os.environ.get('LOCALAPPDATA', '')):
            c.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    elif platform.system() == 'Darwin':
        c.append('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    else:
        c += ['/usr/bin/google-chrome', '/usr/bin/chromium', '/opt/pw-browsers/chromium']
    for p in c:
        if p and os.path.isfile(p):
            return p
    return ''


def where():
    print('python :', VPY)
    print('deno   :', deno_path())
    print('chrome :', chrome_path() or '(Playwright chromium)')
    print('skill  :', SKILL)


def new(folder):
    for sub in ('img', 'clips', 'frames', 'cs', 'fonts'):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
    for f in ('engine.html', 'mg.js'):
        shutil.copy(os.path.join(SCRIPTS, f), folder)
    fd = os.path.join(SKILL, 'assets', 'fonts')
    if not os.path.exists(os.path.join(fd, 'russo.ttf')):
        fonts()
    for f in os.listdir(fd):
        shutil.copy(os.path.join(fd, f), os.path.join(folder, 'fonts'))
    print('OK - project ready:', os.path.abspath(folder))


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    cmd, args = sys.argv[1], sys.argv[2:]
    env = dict(os.environ, PYTHONIOENCODING='utf-8', YMI_TOOLS=TOOLS, CHROME_PATH=chrome_path())
    if cmd == 'setup':
        setup()
    elif cmd == 'new':
        new(args[0])
    elif cmd == 'where':
        where()
    elif cmd == 'yt':
        ytdlp = os.path.join(VBIN, 'yt-dlp.exe' if WIN else 'yt-dlp')
        d = deno_path()
        sys.exit(subprocess.run([ytdlp] + (['--js-runtimes', f'deno:{d}'] if d else []) + args, env=env).returncode)
    elif cmd == 'py':
        script = args[0] if os.path.isabs(args[0]) or os.path.exists(args[0]) else os.path.join(SCRIPTS, args[0])
        sys.exit(subprocess.run([VPY, script] + args[1:], env=env).returncode)
    elif cmd in ('render', 'snap'):
        js = os.path.join(SCRIPTS, 'render.js' if cmd == 'render' else 'snap.js')
        sys.exit(subprocess.run([shutil.which('node'), js] + args, env=env).returncode)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
