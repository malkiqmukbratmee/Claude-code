"""Builds the library catalog: every template for ~3.6 s with its number, using the project's assets.
usage (inside a project folder made by `ymi.py new`):  python ymi.py py <skill>/library/catalog.py assets.json
assets.json = {"people": [img, ...6+], "group": img, "article": img, "clips": [[src, ss, crop|null], ...3], "logos": [img|null ...]}
-> shots.json; then extract.py / render as usual."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mglib import *

A = json.load(open(sys.argv[1], encoding='utf-8'))
P, C = A['people'], A['clips']
D = 3.6
S = []
names = []


def add(title, fn, *a, **k):
    i = len(names)
    t0 = round(i * D, 3)
    sh = fn(f's{i:02d}', t0, round(t0 + D, 3), *a, **k)
    for s in sh:
        s['els'].append(dict(k='label', t=t0, x=60, y=50, text=title, style='tag', size=26, anchor='l', cps=200, hud=True))
    S.extend(sh)
    names.append(title)


add('01 КЛИП + ЕТИКЕТ', T01_clip_tag, C[0][0], C[0][1], tag='bTV, 19.02.2022', crop=C[0][2])
add('02 ИНТЕРВЮ Ч/Б + ДУМА', T02_clip_bigword, C[1][0], C[1][1], 'ИСТИНАТА', crop=C[1][2], at=[D + 1.2])
add('03 ИНТЕРВЮ + СУБТИТРИ', T03_clip_subtitle, C[2][0], C[2][1], 'Тя не знаеше какво я очаква след шоуто', hl=[5, 6, 7, 8], crop=C[2][2])
add('04 КЛИП В РАМКА', T04_clip_inset, C[0][0], C[0][1] + 6, crop=C[0][2], caption='АРХИВ 2022')
add('05 СНИМКА + ИМЕ', T05_photo_name, P[0], 'ЕВА ГЕОРГИЕВА', role='ПЕВИЦА')
add('06 ОТПАДА', T06_photo_out, P[0], 'ОТПАДА')
add('07 ПРЕДИ / СЕГА', T07_then_now, P[5], P[4], 'МОНИКА, 2000-ТЕ', 'ДЕСИСЛАВА МАРИНОВА')
add('08 ГРУПОВА + ИМЕНА', T08_group_names, A['group'], [('Наум', (420, 190), (700, 420)), ('Виктор', (1500, 200), (1200, 430))])
add('09 КАРТИЧКА + ЦИТАТ', T09_postcard_quote, P[1], '"Тя е родена за сцената"')
add('10 РЕД ПОРТРЕТИ + ПЕЧАТ', T10_portrait_row, [(P[0], 'ЕВА'), (P[2], 'ДЖИЯ'), (P[3], 'КИАРА'), (P[4], 'ЙОАНА'), (P[1], 'ВИКТОР')], target=3, stamp='ИЗГОНЕНА')
add('11 ДВА ОТБОРА', T11_teams, ('ПЕВИЦИ', P[0:3]), ('ОСТАНАЛИТЕ', P[3:6]))
add('12 ТЪЛПА + X', T12_people_grid, n=40, cols=10, xs=[3, 7, 12, 18, 21, 26, 33, 38], word='1 ОТ 5')
add('13 ВСИЧКИ ГЛЕДАТ', T13_people_ring, center_img=P[1], label='ЕРГЕНЪТ')
add('14 ДИАГРАМА', T14_diagram, [dict(x=560, y=480, text='THE BACHELOR'), dict(x=1360, y=480, text='ЕРГЕНЪТ'), dict(x=960, y=210, text='WARNER BROS.')],
    [(0, 1, 'arrow'), (2, 0, 'line'), (2, 1, 'line')])
add('15 ЦЕНТЪР + ВРЪЗКИ', T15_hub, center_text='ЕРГЕНЪТ', spokes=[dict(text='ПЕВИЦИ', img=P[0], cover=True), dict(text='МОДЕЛИ', img=P[3], cover=True), dict(text='ТУРЦИЯ'), dict(text='bTV'), dict(text='ВОИН', img=P[1], cover=True)])
add('16 ЛОГА В РЕД', T16_logo_row, [dict(text='bTV', label='bTV'), dict(text='NOVA', label='NOVA'), dict(text='БНТ', label='БНТ'), dict(text='VOYO', label='VOYO')])
add('17 БЯЛА ДЪСКА', T17_whiteboard, 'Как да спечели шоуто?', ['песни', 'слава', 'любов?'])
add('18 ТЕБЕШИР', T18_chalkboard, ['ШОУ', '$', '?'])
add('19 ГОДИНА', T19_year, 2026, frm=2014, label='СЕЗОН 5')
add('20 ГОЛЯМО ЧИСЛО', T20_number, 1200000, suf='', label='ЗРИТЕЛИ НА ВЕЧЕР')
add('21 ТАЙМЛАЙН + ЛУПА', T21_timeline, [('2022', P[0], 'ЕВА'), ('2023', P[2], 'ДЖИЯ'), ('2024', P[3], 'КИАРА')], lens_at=None)
add('22 ДНИ МЕЖДУ', T22_days, 'ПЕТЪК', 'ВТОРНИК', '5 ДНИ')
add('23 СТЪЛБОВЕ', T23_bars, [dict(label='СЕЗОН 1', value=1.2, suf=' млн', dec=1), dict(label='СЕЗОН 2', value=0.9, suf=' млн', dec=1), dict(label='СЕЗОН 3', value=1.5, suf=' млн', dec=1)])
add('24 СТАТИЯ + МАРКЕР', T24_article, A['article'], [[300, 12, 720, 112]])
add('25 ПОСТ + МАРКЕР', T25_post, 'Ева Георгиева', '@evageorgieva', 'Благодаря на всички, които гласуваха. Това е само началото на моя път.', avatar=P[0], hl=[8, 9, 10], foot='20 февруари 2022')
add('26 ЧАТ', T26_chat, [('r', 'Ще участваш ли в шоуто?'), ('l', 'Не, благодаря.')], head='Джия', headav=P[2])
add('27 ГЛАС + ЦИТАТ', T27_voice, P[4], 'ГЛАС НА ЙОАНА', quote='Никой не знаеше, че преподавам химия.', hl=[5, 6])
add('28 ЦИТАТ + СНИМКА', T28_quote_photo, P[1], 'Търсех истинска връзка, не шоу.', 'ВИКТОР СТОЯНОВ', hl=[2, 3])
add('30 ГЛАВА', T30_chapter, 'ЧАСТ 2', 'УЧИТЕЛКАТА ПО ХИМИЯ')
save(S, round(len(names) * D, 3))
print('\n'.join(names))
