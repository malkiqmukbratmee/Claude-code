"""Builds the library catalog: every template for ~3.6 s with its number, using the project's assets.
usage (inside a project folder made by `ymi.py new`):  python ymi.py py <skill>/library/catalog.py assets.json
assets.json = {"people": {"eva": img, ...}, "group": img, "article": img, "clips": [[src, ss, crop|null] x4], "maps": {"tur": {d, pin}}}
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


G = A.get('group_names', [('кандидатка', (330, 170), (300, 430)), ('кандидатка', (1450, 150), (1560, 400))])
add('01 КЛИП + ЕТИКЕТ', T01_clip_tag, C[0][0], C[0][1], tag='bTV, 19.02.2022', crop=C[0][2])
add('02 ИНТЕРВЮ Ч/Б + ДУМА', T02_clip_bigword, C[1][0], C[1][1], 'ИСТИНАТА', crop=C[1][2], at=[D + 1.2])
add('03 ИНТЕРВЮ + СУБТИТРИ', T03_clip_subtitle, C[2][0], C[2][1], 'Тук стои истинската реплика от интервюто', hl=[3, 4], crop=C[2][2])
add('04 КЛИП В РАМКА', T04_clip_inset, C[3][0], C[3][1], crop=C[3][2], caption='АРХИВ, bTV')
add('05 СНИМКА + ИМЕ', T05_photo_name, P['eva'], 'ЕВА ГЕОРГИЕВА', role='ПЕВИЦА')
add('06 ОТПАДА', T06_photo_out, P['eva'], 'ОТПАДА')
add('07 ПРЕДИ / СЕГА', T07_then_now, P['joana_then'], P['joana'], 'МОНИКА, 2000-ТЕ', 'ДЕСИСЛАВА МАРИНОВА')
add('08 ГРУПОВА + ИМЕНА', T08_group_names, A['group'], G)
add('09 КАРТИЧКА + ЦИТАТ', T09_postcard_quote, A['group'], '"Тук стои истинският цитат"')
add('10 РЕД ПОРТРЕТИ + ПЕЧАТ', T10_portrait_row, [(P['eva'], 'ЕВА'), (P['gia'], 'ДЖИЯ'), (P['kiara'], 'КИАРА'), (P['emily'], 'ЕМИЛИ'), (P['joana'], 'ЙОАНА')], target=0, stamp='ОТПАДНА')
add('11 ДВА ОТБОРА', T11_teams, ('УЧАСТНИЧКИ', [P['eva'], P['gia'], P['kiara']]), ('ЕРГЕНИ', [P['viktor'], P['genchev'], P['alek']]))
add('12 ТЪЛПА + X', T12_people_grid, n=40, cols=10, xs=[3, 7, 12, 18, 21, 26, 33, 38], word='1 ОТ 5')
add('13 ВСИЧКИ ГЛЕДАТ', T13_people_ring, center_img=P['viktor'], label='ЕРГЕНЪТ')
add('14 ДИАГРАМА', T14_diagram, [dict(x=560, y=480, text='THE BACHELOR'), dict(x=1360, y=480, text='ЕРГЕНЪТ'), dict(x=960, y=210, text='WARNER BROS.')],
    [(0, 1, 'arrow'), (2, 0, 'line'), (2, 1, 'line')])
add('15 ЦЕНТЪР + ВРЪЗКИ', T15_hub, center_text='ЕРГЕНЪТ', spokes=[dict(text='ВОДЕЩ', img=P['naum'], cover=True), dict(text='ЕРГЕН', img=P['viktor'], cover=True), dict(text='ТУРЦИЯ'), dict(text='bTV'), dict(text='ПЕВИЦИ', img=P['eva'], cover=True)])
add('16 ЛОГА В РЕД', T16_logo_row, [dict(text='bTV', label='bTV'), dict(text='NOVA', label='NOVA'), dict(text='БНТ', label='БНТ'), dict(text='VOYO', label='VOYO')])
add('17 БЯЛА ДЪСКА', T17_whiteboard, 'Планът след шоуто', ['песни', 'турнета', 'реклами'])
add('18 ТЕБЕШИР', T18_chalkboard, ['ШОУ', '$', '?'])
add('19 ГОДИНА', T19_year, 2022, frm=2010, label='ПРЕМИЕРА НА ЕРГЕНЪТ')
add('20 ГОЛЯМО ЧИСЛО', T20_number, 1200000, label='ПРИМЕРНО ЧИСЛО')
add('21 ТАЙМЛАЙН', T21_timeline, [('2022', P['eva'], 'ЕВА'), ('2023', P['gia'], 'ДЖИЯ'), ('2024', P['kiara'], 'КИАРА')])
add('22 ДНИ МЕЖДУ', T22_days, 'ПЕТЪК', 'ВТОРНИК', '5 ДНИ')
add('23 СТЪЛБОВЕ', T23_bars, [dict(label='ПРИМЕР А', value=1.2, suf=' млн', dec=1), dict(label='ПРИМЕР Б', value=0.9, suf=' млн', dec=1), dict(label='ПРИМЕР В', value=1.5, suf=' млн', dec=1)])
add('24 СТАТИЯ + МАРКЕР', T24_article, A['article'], [[300, 12, 720, 112]])
add('25 ПОСТ + МАРКЕР', T25_post, 'Име Фамилия', '@profil', 'Тук стои истинският текст на поста, а най-важната част е подчертана.', hl=[8, 9, 10], foot='дата на публикуване')
add('26 ЧАТ', T26_chat, [('r', 'Ще участваш ли в шоуто?'), ('l', 'Не, благодаря.')], head='Примерен разговор')
add('27 ГЛАС + ЦИТАТ', T27_voice, None, 'ПРИМЕРЕН ЗАПИС', quote='Тук стои истинският цитат от записа.', hl=[4, 5])
add('28 ЦИТАТ + СНИМКА', T28_quote_photo, P['viktor'], 'Тук стои истинският цитат от интервю.', 'ИМЕ ФАМИЛИЯ', hl=[3, 4])
add('29 КАРТА + ПИН', T29_map_pin, 'tur', A['maps']['tur']['pin'], 'ФЕТХИЕ, ТУРЦИЯ') if A.get('maps') else None
add('30 ГЛАВА', T30_chapter, 'ЧАСТ 2', 'УЧИТЕЛКАТА ПО ХИМИЯ')
save(S, round(len(names) * D, 3), maps=A.get('maps'))
print('\n'.join(names))
