"""Turns tools/cache/transit_raw.json (from fetch_transit.py) into data/transit.json:
the two BART tracks from beyond West Oakland to beyond Balboa Park (through the Transbay Tube
and the Market Street and Mission Street subways), the BART stations with their platforms and
street entrances, the Muni Metro platforms (the stops trains make), and the Caltrain stations
at 4th & King and 22nd Street. Coordinates are map units (10 m), as in meta.json.
Data (c) OpenStreetMap contributors, ODbL."""
import json, math, os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
E = json.load(open(os.path.join(HERE, 'cache', 'transit_raw.json'), encoding='utf-8'))['elements']
PJ = json.load(open(os.path.join(ROOT, 'data', 'meta.json')))['proj']
LL = lambda la, lo: ((lo - PJ['lon0']) * PJ['kx'], -(la - PJ['lat0']) * PJ['kz'])
r2 = lambda v: round(v, 2)
key = lambda g: (round(g['lat'], 7), round(g['lon'], 7))

STATIONS = [  # name as shown, OSM name, kind, depth of the rails below the street (map units)
    ('West Oakland', 'West Oakland', 'aerial', 0),
    ('Embarcadero', 'Embarcadero', 'market', 2.3),
    ('Montgomery St', 'Montgomery Street', 'market', 2.3),
    ('Powell St', 'Powell Street', 'market', 2.3),
    ('Civic Center / UN Plaza', 'Civic Center', 'market', 2.3),
    ('16th St Mission', '16th Street Mission', 'mission', 1.6),
    ('24th St Mission', '24th Street Mission', 'mission', 1.6),
    ('Glen Park', 'Glen Park', 'mission', 1.5),
    ('Balboa Park', 'Balboa Park', 'grade', 0),
]

def wpts(w):
    return [LL(g['lat'], g['lon']) for g in w['geometry']]

def centroid(p):
    return (sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p))

# ---- the two BART tracks: follow each track from a point near Balboa Park in both directions,
# at every switch taking the straightest way on
M = [e for e in E if e['type'] == 'way' and e['tags'].get('name') == 'M-Line' and not e['tags'].get('service')]
adj = defaultdict(list)
for w in M:
    adj[key(w['geometry'][0])].append((w, 0))
    adj[key(w['geometry'][-1])].append((w, 1))

def flag(t):
    return -1 if t.get('tunnel') == 'yes' else 1 if t.get('bridge') == 'yes' else 0

def walk(w, rev):
    """points of way w (reversed if rev) and onward, straightest at each switch"""
    out, used = [], {w['id']}
    while True:
        g = w['geometry'][::-1] if rev else w['geometry']
        f = flag(w['tags'])
        for i, q in enumerate(g):
            if out and i == 0:
                continue
            x, z = LL(q['lat'], q['lon'])
            out.append([x, z, f])
        endk = key(g[-1])
        hx, hz = out[-1][0] - out[-2][0], out[-1][1] - out[-2][1]
        best, bd = None, -2
        for (nw, end) in adj[endk]:
            if nw['id'] in used:
                continue
            ng = nw['geometry'] if end == 0 else nw['geometry'][::-1]
            a, b = LL(ng[0]['lat'], ng[0]['lon']), LL(ng[1]['lat'], ng[1]['lon'])
            dx, dz = b[0] - a[0], b[1] - a[1]
            c = (hx * dx + hz * dz) / ((math.hypot(hx, hz) * math.hypot(dx, dz)) or 1)
            if c > bd:
                bd, best = c, (nw, end == 1)
        if not best or bd < 0.5:
            return out
        w, rev = best
        used.add(w['id'])

tracks = []
for w in M:  # the ways crossing the line z = 560 (south of Balboa Park) are the two tracks
    p = wpts(w)
    if any((p[i][1] - 560) * (p[i + 1][1] - 560) <= 0 for i in range(len(p) - 1)) and len(tracks) < 2:
        north = walk(w, p[0][1] < p[-1][1])           # towards the city
        south = walk(w, not (p[0][1] < p[-1][1]))     # towards Daly City
        pts = south[::-1] + north[len(p):]
        # keep from the city limit in the south to the edge of the map in Oakland
        pts = [q for q in pts if q[1] < 705 and q[0] < 1494]
        tracks.append([[r2(q[0]), r2(q[1]), q[2]] for q in pts])
assert len(tracks) == 2, len(tracks)

# ---- stations, platforms and entrances
nodes = [e for e in E if e['type'] == 'node']
ways = [e for e in E if e['type'] == 'way']
stations = []
for show, osm, kind, depth in STATIONS:
    st = next(e for e in nodes if (e['tags'].get('railway') == 'station' or e['tags'].get('public_transport') == 'station')
              and e['tags'].get('name', '').startswith(osm) and 'BART' in e['tags'].get('network', 'BART'))
    x, z = LL(st['lat'], st['lon'])
    ents = []
    for e in nodes:
        t = e['tags']
        if t.get('railway') != 'subway_entrance' or t.get('entrance') == 'elevator':
            continue
        ex, ez = LL(e['lat'], e['lon'])
        if math.hypot(ex - x, ez - z) < 17:
            lv = str(t.get('level', '0'))
            if lv.strip() in ('-1', '-0.5'):  # inside a sunken plaza or a mall: no stair from the street
                continue
            ents.append([r2(ex), r2(ez), t.get('ref', ''), t.get('name', '')])
    stations.append({'n': show, 'x': r2(x), 'z': r2(z), 'k': kind, 'd': depth, 'ent': ents})

# Muni Metro platforms: where streetcars and light rail trains stop (subway level ones flagged)
muni = []
for w in ways:
    t = w['tags']
    if (t.get('railway') == 'platform' or t.get('public_transport') == 'platform') and 'Muni' in t.get('network', '') + t.get('operator', ''):
        c = centroid(wpts(w))
        muni.append([r2(c[0]), r2(c[1]), 1 if t.get('level') == '-2' or t.get('layer') == '-2' else 0])

# Caltrain: the 4th & King depot building and platforms, the 22nd Street platforms
def near(x, z, cx, cz, r):
    return math.hypot(x - cx, z - cz) < r
kx, kz = LL(37.7763649, -122.394938)
sx, sz = LL(37.757286, -122.3923999)
king = {'bld': None, 'plat': []}
s22 = []
for w in ways:
    t = w['tags']
    p = wpts(w)
    c = centroid(p)
    if t.get('building') == 'train_station' and near(*c, kx, kz, 6):
        king['bld'] = [[r2(a), r2(b)] for a, b in p[:-1]]
        king['h'] = float(t.get('height', 5)) / 10
    if t.get('network') == 'Caltrain' and t.get('railway') == 'platform':
        if near(*c, kx, kz, 30):
            king['plat'].append({'ref': t.get('ref', ''), 'p': [[r2(a), r2(b)] for a, b in p[:-1]]})
        elif near(*c, sx, sz, 6):
            s22.append({'ref': t.get('ref', ''), 'p': [[r2(a), r2(b)] for a, b in p]})

# the footprints of the underground stations: the city's building layer must not draw them as buildings above ground
ugbld = []
for w in ways:
    t = w['tags']
    if t.get('building') and (str(t.get('layer', '0')).startswith('-') or t.get('location') == 'underground'):
        ugbld.append([[r2(a), r2(b)] for a, b in wpts(w)[:-1]])

out = {'attr': 'Data (c) OpenStreetMap contributors, ODbL',
       'bart': {'tracks': tracks, 'stations': stations},
       'muni': muni,
       'ugbld': ugbld,
       'caltrain': {'king': king, 's22': {'x': r2(sx), 'z': r2(sz), 'plat': s22}}}
dst = os.path.join(ROOT, 'data', 'transit.json')
json.dump(out, open(dst, 'w'), separators=(',', ':'))
print('tracks', [len(t) for t in tracks], 'stations', len(stations), 'entrances', sum(len(s['ent']) for s in stations),
      'muni platforms', len(muni), 'king platforms', len(king['plat']), '22nd platforms', len(s22), os.path.getsize(dst), 'bytes')
for t in tracks:
    print('track from', t[0][:2], 'to', t[-1][:2])
