# MODEL EXAMPLE - the approved "Ергенът / певиците" intro (114 s, 34 shots, ~44 s of real video).
# Copy this pattern: write a small gen.py per project that builds shots.json with helpers, then
#   python ymi.py py gen.py  ->  shots.json  ->  extract.py  ->  render
# Times are seconds on the tightened voice (transcript of voice_only.wav). Shots are back to back.
# Look at what alternates: light diagram -> clip -> photo over blurred video -> clip -> blue chapter title ...
import json, math
P = 'img/'
def L(t, x, y, text, **k): return dict(k='label', t=t, x=x, y=y, text=text, **k)              # small typed label
def PH(t, x, y, w, h, src, **k): return dict(k='photo', t=t, x=x, y=y, w=w, h=h, src=P + src, **k)  # framed photo, pixel reveal
def LN(t, pts, **k): return dict(k='line', t=t, pts=pts, **k)
def AR(t, pts, **k): return dict(k='arrow', t=t, pts=pts, **k)
def ND(t, x, y, **k): return dict(k='node', t=t, x=x, y=y, **k)
shots = []
def scene(id, t0, t1, els, cam=None, theme='dark', **k):
    # theme: light | blue | dark ; add src+ss(+crop) for a blurred VIDEO backdrop, or bgimg for a blurred PHOTO backdrop
    shots.append(dict(id=id, type='scene', t0=t0, t1=t1, theme=theme, els=els, cam=cam or [[t0, 960, 540, 1.0], [t1, 960, 540, 1.04]], **k))
def clip(id, t0, t1, src, ss, crop=None, els=None):
    # real b-roll, <= 5 s, crop removes TV logos; els = optional small tag (place/date/name) bottom-left
    shots.append(dict(id=id, type='clip', t0=t0, t1=t1, src='clips/' + src, ss=ss, crop=crop, els=els or [], kb=[1.0, 1.06]))
TAG = dict(style='tag', size=30, anchor='l', cps=40)
C_BTV = [0.12, 0.12, 0.88, 0.88]   # crops away the bTV bug (top-right) and the bottom ticker

scene('a', 0.0, 1.08, [dict(k='title', t=0.05, x=960, y=540, text='ПЕВИЦИТЕ ОТ ЕРГЕНЪТ', size=70, cps=45)],
      [[0, 960, 540, 1.0], [1.08, 960, 540, 1.05]], src='clips/DChIIKHhBdw.mp4', ss=10.0, crop=C_BTV)
scene('b', 1.08, 4.98, [
  ND(1.08, 1260, 560, s=90), L(1.2, 1260, 665, 'ЕРГЕНЪТ', size=30),
  ND(2.54, 660, 560, s=90), L(2.6, 660, 665, 'THE BACHELOR', size=30),
  AR(2.95, [[710, 560], [1205, 560]], dur=0.5, dash='10 8'),
  ND(3.72, 960, 360, s=70), L(3.8, 960, 285, 'WARNER BROS.', size=28),
  LN(4.0, [[960, 395], [960, 460], [660, 460], [660, 513]], dur=0.5),
  LN(4.0, [[960, 460], [1260, 460], [1260, 513]], dur=0.5),
], [[1.08, 1100, 560, 1.15], [3.6, 960, 520, 1.0], [4.98, 960, 500, 1.04]], theme='light')
clip('c1', 4.98, 8.74, 'IxIuGyMM9W0.mp4', 3.0, [0.2, 0.06, 0.72, 0.72], [L(6.48, 110, 950, 'bTV, 19.02.2022', **TAG)])
clip('c2', 8.74, 10.58, 'kqEE-zCbu-8.mp4', 15.0, [0.1, 0.0, 0.8, 0.8], [L(9.56, 110, 950, 'ФЕТХИЕ, ТУРЦИЯ', **TAG)])
scene('e', 10.58, 11.78, [PH(10.62, 960, 500, 240, 300, 'p_naum.jpg'), L(11.18, 960, 690, 'НАУМ ШОПОВ ВОДЕЩ', size=30)],
      [[10.58, 960, 540, 1.0], [11.78, 960, 540, 1.06]], src='clips/kqEE-zCbu-8.mp4', ss=17.0, crop=[0.1, 0.0, 0.8, 0.8])
gx, gy, gap = 472, 380, 92
scene('f', 11.78, 13.50, [
  dict(k='people', t=11.82, x=gx, y=gy, n=22, cols=11, s=56, gap=gap, gapy=120, stagger=0.04, color='#41454d', hi=[dict(j=3, t=13.5, c='acc')]),
  dict(k='people', t=12.94, x=915, y=650, n=1, s=90, color='#6271ff'),
], [[11.78, 960, 520, 1.0], [13.5, 820, 450, 1.25]], theme='light')
scene('g', 13.50, 17.38, [PH(13.55, 960, 480, 300, 375, 'p_eva.jpg'), L(14.5, 960, 705, 'ЕВА ГЕОРГИЕВА', size=34), L(14.9, 960, 760, 'ПЕВИЦА', style='plain', size=22)],
      [[13.5, 960, 540, 1.08], [17.38, 960, 540, 1.0]], bgimg=P + 'p_eva.jpg')
scene('h', 17.38, 19.14, [
  PH(17.38, 640, 520, 260, 325, 'p_eva.jpg', rv=0.01),
  LN(17.6, [[775, 520], [1145, 520]], dur=0.5, color='#6271ff', wd=4),
  PH(18.24, 1280, 520, 260, 325, 'p_viktor.jpg'), L(18.4, 1280, 720, 'ВИКТОР СТОЯНОВ', size=28),
], [[17.38, 960, 540, 1.0], [19.14, 960, 540, 1.05]], theme='light')
clip('c3', 19.14, 23.14, 'IxIuGyMM9W0.mp4', 36.0, [0.2, 0.06, 0.72, 0.72])
clip('c4', 23.14, 25.18, 'IxIuGyMM9W0.mp4', 48.0, [0.2, 0.06, 0.72, 0.72])
scene('j', 25.18, 26.44, [PH(25.18, 960, 500, 280, 350, 'p_eva.jpg', rv=0.01, red=25.4), L(25.4, 960, 720, 'ОТПАДА', style='tag', size=30, red=25.4)],
      [[25.18, 960, 540, 1.0], [26.44, 960, 540, 1.08]])
clip('c5', 26.44, 28.52, 'DChIIKHhBdw.mp4', 6.0, C_BTV)

# one long light timeline shared by three scenes (the camera travels along it; years only, no extra text)
X1, X2, X3, X4, AY = 500, 1300, 2300, 3200, 680
def tl(t):
    return [
      LN(t, [[200, AY], [3700, AY]], dur=1.4, wd=4),
      ND(t + 0.1, X1, AY, s=40), L(t + 0.2, X1, AY + 60, '2022', style='plain', size=28),
      PH(t + 0.1, X1, 450, 190, 238, 'p_eva.jpg', rv=0.3, gray=t + 0.2),
      ND(1.02 + t, X2, AY, s=40), L(1.1 + t, X2, AY + 60, '2023', style='plain', size=28),
      PH(2.34 + t, X2, 450, 220, 275, 'p_gia.jpg'), L(3.58 + t, X2, 625, 'ДЖИЯ', size=26),
    ]
s_tl = tl(28.52)
scene('l', 28.52, 36.40, s_tl, [[28.52, 700, 560, 1.15], [30.5, 1100, 540, 1.15], [36.4, 1250, 520, 1.2]], theme='light')
s2 = [dict(e, t=min(e['t'], 39.4)) for e in s_tl] + [
  ND(39.4, X3, AY, s=40), L(39.5, X3, AY + 60, '2024', style='plain', size=28),
  PH(39.9, X3, 450, 220, 275, 'p_kiara.jpg'), L(40.0, X3, 625, 'КИАРА', size=26),
  ND(41.6, X4, AY, s=40), L(41.7, X4, AY + 60, '2025', style='plain', size=28),
  PH(41.38, X4, 450, 220, 275, 'p_emily.jpg'), L(41.6, X4, 625, 'ЕМИЛИ', size=26),
]
scene('n', 39.40, 45.96, s2, [[39.4, 1700, 540, 1.1], [40.2, 2300, 520, 1.2], [41.0, 2320, 520, 1.2], [41.9, 3150, 500, 1.2], [45.96, 3200, 480, 1.3]], theme='light')
clip('c6', 36.40, 39.40, 'K469vFyUusk.mp4', 72.0, C_BTV, [L(37.54, 110, 950, 'ДЖИЯ И ЕВГЕНИ ГЕНЧЕВ', **TAG)])
clip('c7', 45.96, 50.40, 'BYqVE13AIVg.mp4', 96.0, [0.05, 0.05, 0.9, 0.9], [L(47.3, 110, 950, '„НЕКА ДА СИ ЗНАЯТ“ ЕМИЛИ, АНГЕЛ И ДЖАМАЙКАТА', **TAG)])
s3 = [dict(e, t=min(e['t'], 50.4)) for e in s2] + [
  dict(k='lens', t=53.1, r=230, path=[[53.1, X1, 450], [54.4, X2, 450], [55.5, X3, 450], [56.6, X4, 450], [58.0, 1950, 450]], out=59.7),
  L(60.3, 960, 935, 'СЛЕДА №1', style='tag', size=36, hud=True, acc=60.3),
]
for e in s3:
    if e.get('k') == 'photo' and e['src'] != P + 'p_eva.jpg': e['gray'] = 57.9
scene('p', 50.40, 61.14, s3, [[50.4, 3100, 500, 1.1], [52.4, 1950, 520, 0.46], [61.14, 1950, 520, 0.48]], theme='light')

# the ONE big text of this minute: a blue chapter card
scene('q', 61.14, 64.84, [dict(k='title', t=61.14, x=960, y=500, text='УЧИТЕЛКАТА ПО ХИМИЯ', size=72, cps=40),
                          L(62.3, 960, 620, 'ФЕВРУАРИ 2026', style='tag', size=30, cps=30)],
      [[61.14, 960, 540, 1.0], [64.84, 960, 540, 1.06]], theme='blue')
scene('r', 64.84, 69.36, [   # then / now split
  PH(64.9, 620, 500, 340, 425, 'joana_then.jpg'), L(68.1, 620, 755, 'МОНИКА, 2000-ТЕ', size=28),
  PH(65.9, 1300, 500, 340, 425, 'p_joana.jpg'), L(67.16, 1300, 755, 'ДЕСИСЛАВА МАРИНОВА', size=28),
], [[64.84, 960, 540, 1.0], [69.36, 960, 540, 1.05]], theme='light')
clip('c8', 69.36, 72.46, 'q5mz0avZWuM.mp4', 36.0, [0.13, 0.1, 0.75, 0.75])
clip('c9', 72.46, 73.84, '2iUfewkEgJw.mp4', 25.2, [0.13, 0.12, 0.87, 0.87])
scene('u', 73.84, 75.08, [PH(73.84, 960, 500, 300, 375, 'p_joana.jpg', rv=0.01, gray=74.14)], [[73.84, 960, 540, 1.0], [75.08, 960, 540, 0.95]])
clip('c10', 75.08, 77.38, 'jQPBSliS0iI.mp4', 2.0, None, [L(75.3, 110, 950, 'УЧИТЕЛ ПО ХИМИЯ ОТ 2018', **TAG)])
clip('c11', 77.38, 80.14, 'Gba9UehJIHs.mp4', 8.0, [0.2, 0.0, 0.8, 0.8])
scene('x', 80.14, 82.92, [dict(k='article', t=80.14, x=960, y=110, w=1100, src=P + 'art_hotnews_c.png', hl=[[300, 12, 720, 112, 80.62]])],
      [[80.14, 960, 520, 1.0], [82.92, 960, 470, 1.12]], theme='light')
clip('c12', 82.92, 87.82, 'CnD3rM2JO_A.mp4', 0.0, [0.05, 0.05, 0.9, 0.9])
clip('c12b', 87.82, 89.10, 'CnD3rM2JO_A.mp4', 12.0, [0.05, 0.05, 0.9, 0.9])
scene('z', 89.10, 91.28, [
  L(89.16, 960, 470, 'ЗАВРЪЩАНЕ', size=60, acc=89.2, cps=40),
  L(89.76, 960, 600, 'ЛЮБОВ', size=44, cps=40, red=90.2),
  LN(90.2, [[885, 600], [1035, 600]], dur=0.3, color='#ff4d4f', wd=6),
], [[89.10, 960, 540, 1.0], [91.28, 960, 540, 1.06]], theme='blue')
els = [ND(91.3, 960, 540, s=120)]
for i in range(10):   # ring of people pointing at one node ("everyone talks about the show")
    a = -math.pi / 2 + i * 2 * math.pi / 10; px, py = 960 + 380 * math.cos(a), 540 + 320 * math.sin(a)
    els.append(dict(k='people', t=91.6 + i * 0.05, x=px - 22, y=py - 26, n=1, s=44, color='#c9ccd3'))
    els.append(AR(92.3 + i * 0.07, [[px - 30 * math.cos(a), py - 30 * math.sin(a)], [960 + 125 * math.cos(a), 540 + 110 * math.sin(a)]], dur=0.5, color='#c9ccd3'))
els += [L(93.9, 960, 690, 'ЕРГЕНЪТ', size=30)]
scene('aa', 91.28, 94.50, els, [[91.28, 960, 540, 0.9], [94.5, 960, 540, 1.0]], src='clips/DChIIKHhBdw.mp4', ss=20.0, crop=C_BTV)
clip('c13', 94.50, 97.86, 'FH2wwCwk0K0.mp4', 21.0, C_BTV, [L(96.68, 110, 950, 'КИАРА И АЛЕК ЕРГЕНЪТ 2024', **TAG)])
clip('c14', 97.86, 101.80, 'FH2wwCwk0K0.mp4', 60.0, C_BTV)
scene('ad', 101.80, 103.48, [PH(101.8, 700, 520, 260, 325, 'p_kiara.jpg', rv=0.3), L(101.9, 700, 720, 'В ШОУТО', size=28),
                             PH(101.9, 1220, 520, 260, 325, 'p_kiara.jpg', rv=0.3, gray=102.3), L(102.0, 1220, 720, 'В ЖИВОТА', size=28)],
      [[101.8, 960, 540, 1.0], [103.48, 960, 540, 1.05]], theme='light')
scene('ae', 103.48, 109.50, [
  PH(103.5, 700, 480, 260, 325, 'p_eva.jpg', rv=0.4), L(103.6, 700, 680, 'ЕВА', size=28),
  LN(104.0, [[835, 480], [1085, 480]], dur=0.4, dash='10 8'),
  PH(104.14, 1220, 480, 220, 275, 'p_viktor.jpg'), L(104.3, 1220, 655, 'ВИКТОР', size=26),
  L(108.72, 960, 820, 'ОНЛАЙН ФОРМАТ', style='tag', size=34, acc=108.72),
], [[103.48, 960, 540, 1.0], [109.5, 960, 560, 1.06]], bgimg=P + 'p_eva.jpg')
scene('af', 109.50, 114.05, [
  LN(110.0, [[360, 560], [1060, 560]], dur=0.6, color='#6271ff', wd=8),
  L(110.1, 710, 500, 'ШОУТО', style='plain', size=30),
  LN(111.42, [[1060, 560], [1660, 560]], dur=0.6, dash='14 12', wd=8),
  L(111.5, 1360, 500, 'СЛЕД ШОУТО', style='plain', size=30),
  L(112.04, 710, 640, 'ПЛАНЪТ', style='tag', size=32, acc=112.04),
  AR(112.5, [[820, 640], [1340, 640]], dur=0.5, color='#6271ff', wd=5),
], [[109.5, 960, 560, 1.0], [114.05, 960, 580, 1.06]], theme='light')

# polish (user feedback): text and photos 15% bigger than the numbers above. Keep this step.
for sh in shots:
    for e in sh.get('els', []):
        if e.get('k') in ('label', 'title'):
            e['size'] = round(e.get('size', 30) * 1.15)
        if e.get('k') == 'photo':
            e['w'] = round(e['w'] * 1.15); e['h'] = round(e['h'] * 1.15)
        assert '·' not in e.get('text', ''), 'no separator dots in on-screen text'
shots.sort(key=lambda s: s['t0'])
for a, b in zip(shots, shots[1:]):
    assert abs(a['t1'] - b['t0']) < 1e-6, (a['id'], a['t1'], b['id'], b['t0'])
json.dump(dict(meta=dict(duration=114.05, maps={}), blurs={}, shots=shots), open('shots.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(shots), 'shots;', 'video seconds:', round(sum(s['t1'] - s['t0'] for s in shots if s['type'] == 'clip'), 1))
