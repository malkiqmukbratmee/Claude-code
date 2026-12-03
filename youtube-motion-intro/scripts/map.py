"""Country outline for the 'map' scene.
usage (inside the project folder): python ymi.py py map.py <ISO3 country, e.g. BGR> <city lat> <city lon>
writes img/map.json {d: svg path in 1920x1080 space, pin: [x, y]} -> copy both into shots.json "meta": {"map": ...}"""
import sys, json, math, urllib.request, os
iso, lat_c, lon_c = sys.argv[1].upper(), float(sys.argv[2]), float(sys.argv[3])
url = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson'
g = json.load(urllib.request.urlopen(url))
f = [x for x in g['features'] if iso in (x['properties'].get('ADM0_A3'), x['properties'].get('ISO_A3'))][0]
geom = f['geometry']; polys = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
lats = [lat for poly in polys for ring in poly for _, lat in ring]; k = math.cos(math.radians(sum(lats) / len(lats)))
pts = [(lon*k, -lat) for poly in polys for ring in poly for lon, lat in ring]
minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts); miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
s = min(1300/(maxx-minx), 820/(maxy-miny)); ox = (1920-(maxx-minx)*s)/2; oy = (1080-(maxy-miny)*s)/2
P = lambda lon, lat: ((lon*k-minx)*s+ox, (-lat-miny)*s+oy)
d = ''.join('M' + ' L'.join('%.1f %.1f' % P(lo, la) for lo, la in ring) + ' Z ' for poly in polys for ring in poly)
os.makedirs('img', exist_ok=True)
pin = P(lon_c, lat_c)
json.dump({'d': d, 'pin': [round(pin[0], 1), round(pin[1], 1)]}, open(os.path.join('img', 'map.json'), 'w', encoding='utf-8'))
print('ok', len(pts), 'points, pin', [round(v) for v in pin])
