# Bakes OpenStreetMap + elevation data into compact files for the 3D page.
# Run: python -I tools/bake.py <raw folder from tools/fetch_osm.py> <out folder>, then python -I tools/pack.py <out folder>,
# copy the .bin/.png/meta.json into data/, and rebuild data/bundle.js with tools/build_bundle.py.
import json, math, os, re, sys, glob, struct, random, time, pickle, hashlib
_T0 = time.time(); _pr = print
def print(*a): _pr('%5.0fs' % (time.time()-_T0), *a, flush=True)
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
RAW, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
random.seed(7)

LON0, LAT0 = -122.4427, 37.7695
phi = math.radians(LAT0)
KX = (111412.84*math.cos(phi) - 93.5*math.cos(3*phi)) / 10   # units per degree lon (1 unit = 10 m)
KZ = (111132.92 - 559.82*math.cos(2*phi) + 1.175*math.cos(4*phi)) / 10
def P(lon, lat): return ((lon-LON0)*KX, -(lat-LAT0)*KZ)
def LL(x, z): return (LON0 + x/KX, LAT0 - z/KZ)
TX0, TX1, TZ0, TZ1 = -2500, 2300, -2300, 1900   # Dogtown (Marin) to Oakland Airport, San Pablo to San Bruno and SFO
# coordinates are stored in 16ths of a unit: buildings as an int16 whole-unit corner each plus int16 offsets, road points as int32, trees as uint16 in 13ths from the corner
def fx16(a): return np.round(np.array(a, dtype=np.float64).reshape(-1, 2)*16).astype(np.int32)
SS = 2                      # mask supersampling (px per unit at draw time)
MW, MH = (TX1-TX0), (TZ1-TZ0)
def px(x, z, s=SS): return ((x-TX0)*s, (z-TZ0)*s)
def load(n):
    els, seen = [], set()
    for f in (n, n+'_n', n+'_n2', n+'_a', n+'_mw', n+'_me', n+'_eb', n+'_pn', n+'_mg', n+'_sf'):   # _a: Alameda and Oakland Airport; _mw, _me, _eb, _pn: tools/fetch_region.py
        fn = os.path.join(RAW, f+'.json')
        if not os.path.exists(fn): continue
        for e in json.load(open(fn, encoding='utf-8'))['elements']:
            k = (e['type'], e['id'])
            if k not in seen: seen.add(k); els.append(e)
    return els

def geom(el): return [P(g['lon'], g['lat']) for g in el.get('geometry', []) if g]
def join_rings(segs):
    segs = [s[:] for s in segs if len(s) > 1]; rings = []
    key = lambda p: (round(p[0], 3), round(p[1], 3))
    while segs:
        r = segs.pop(0)
        for _ in range(10000):
            if key(r[0]) == key(r[-1]): break
            hit = False
            for i, s in enumerate(segs):
                if key(s[0]) == key(r[-1]): r += s[1:]; segs.pop(i); hit = True; break
                if key(s[-1]) == key(r[-1]): r += s[::-1][1:]; segs.pop(i); hit = True; break
            if not hit: break
        rings.append(r)
    return rings
def areas(els):
    """yield (outer_rings, inner_rings, tags) for closed ways and multipolygon relations"""
    for el in els:
        t = el.get('tags', {})
        if el['type'] == 'way':
            g = geom(el)
            if len(g) > 2 and el['nodes'][0] == el['nodes'][-1]: yield [g], [], t
        elif el['type'] == 'relation':
            mem = [m for m in el.get('members', []) if m['type'] == 'way' and 'geometry' in m]
            o = join_rings([[P(g['lon'], g['lat']) for g in m['geometry'] if g] for m in mem if m.get('role') in ('outer', '')])
            i = join_rings([[P(g['lon'], g['lat']) for g in m['geometry'] if g] for m in mem if m.get('role') == 'inner'])
            yield o, i, t
def fill(draw, outer, inner, v, bg=0, s=SS):
    for r in outer:
        if len(r) > 2: draw.polygon([px(*p, s) for p in r], fill=v)
    for r in inner:
        if len(r) > 2: draw.polygon([px(*p, s) for p in r], fill=bg)

# south-east: from the county line at Candlestick straight across the open bay to the south end of Oakland Airport,
# back north over the airport's landside to San Leandro Bay, up the mainland bank of the Tidal Canal (so all of Alameda island is in)
# and along the Oakland Estuary to West Oakland
ALAMEDA_BORDER = [(-122.3450, 37.7020), (-122.3100, 37.6935), (-122.2700, 37.6910), (-122.2350, 37.6905),
    (-122.2050, 37.6905), (-122.1850, 37.6990), (-122.1880, 37.7140), (-122.1980, 37.7260), (-122.2100, 37.7350),
    (-122.2200, 37.7440), (-122.2222, 37.7590), (-122.2228, 37.7620), (-122.2252, 37.7658), (-122.2298, 37.7689),
    (-122.2360, 37.7720), (-122.2400, 37.7740), (-122.2530, 37.7800),
    (-122.2660, 37.7870), (-122.2770, 37.7925), (-122.28925, 37.79995)]
# ---------------- border: SF city limits + a bit of Sausalito + the Bay Bridge's Oakland touchdown
# south edge = the real San Francisco / San Mateo county line (OSM relation 111968), straight along ~37.7082
bnd = json.load(open(os.path.join(RAW, 'boundary.json'), encoding='utf-8'))['elements'][0]
south = sorted({(round(g['lon'], 6), round(g['lat'], 6)) for m in bnd['members'] if m['type'] == 'way' for g in m.get('geometry', [])
                if g['lat'] < 37.712 and -122.522 < g['lon'] < -122.37})
BORDER_LL = [(-122.5290, 37.6000), (-122.4600, 37.6000), (-122.3450, 37.6000),            # Pacifica, San Bruno, the south end of SFO
    (-122.3300, 37.6500), (-122.3100, 37.6900), (-122.2700, 37.6890), (-122.2350, 37.6895), (-122.2050, 37.6900), (-122.1850, 37.6990),
    (-122.1880, 37.7140), (-122.1980, 37.7260), (-122.2100, 37.7350), (-122.2200, 37.7440), (-122.2222, 37.7590), (-122.2228, 37.7620),
    (-122.2252, 37.7658), (-122.2298, 37.7689), (-122.2330, 37.7760), (-122.2330, 37.7900), (-122.2370, 37.8060),            # the Oakland flats, Lake Merritt
    (-122.2380, 37.8220), (-122.2400, 37.8420), (-122.2400, 37.8590), (-122.2450, 37.8760), (-122.2560, 37.8900),           # Rockridge, Claremont, the campus, the Berkeley hills
    (-122.2720, 37.9080), (-122.2850, 37.9230), (-122.2990, 37.9400), (-122.3150, 37.9550), (-122.3190, 37.9720),           # Kensington, El Cerrito, San Pablo
    (-122.3850, 37.9740), (-122.4500, 37.9700), (-122.4800, 37.9760), (-122.5400, 37.9760), (-122.5680, 37.9760),           # San Pablo Bay, San Rafael, San Anselmo
    (-122.5700, 37.9560), (-122.5760, 37.9360), (-122.5900, 37.9270), (-122.6080, 37.9230), (-122.6400, 37.9200),           # Ross valley, Mount Tamalpais
    (-122.6700, 37.9360), (-122.6960, 37.9480), (-122.7200, 37.9440), (-122.7230, 37.9100), (-122.7140, 37.8900),           # Bolinas Ridge, Dogtown, Bolinas
    (-122.6500, 37.8780), (-122.6050, 37.8560), (-122.5650, 37.8280), (-122.5400, 37.8080), (-122.5290, 37.7850)]
BORDER = [P(lo, la) for lo, la in BORDER_LL]
inbImg = Image.new('L', (MW*SS, MH*SS), 0); ImageDraw.Draw(inbImg).polygon([px(*p) for p in BORDER], fill=255)
INB = np.array(inbImg)
def inside(x, z):
    u, v = int((x-TX0)*SS), int((z-TZ0)*SS)
    return 0 <= u < MW*SS and 0 <= v < MH*SS and INB[v, u] > 0
print('border points', len(BORDER))

# ---------------- land / water
print('land mask')
L = Image.new('L', (MW*SS, MH*SS), 128); d = ImageDraw.Draw(L)
for el in load('coast'):
    g = geom(el)
    if len(g) > 1: d.line([px(*p) for p in g], fill=255, width=3)
SEEDS, SEEDLL = [], []
DRY = {'Marin': (-122.596, 37.915), 'San Francisco': (-122.443, 37.76), 'Oakland': (-122.26, 37.82), 'Richmond': (-122.35, 37.94), 'San Bruno': (-122.43, 37.62), 'Alameda': (-122.25, 37.765), 'Tiburon': (-122.462, 37.885)}   # never sea
for lon, lat in [(-122.70, 37.70), (-122.70, 37.86), (-122.60, 37.80), (-122.55, 37.65), (-122.36, 37.65), (-122.43, 37.93), (-122.40, 37.90), (-122.36, 37.87), (-122.42, 37.965), (-122.47, 37.90), (-122.50, 37.945),
                 (-122.46, 37.862), (-122.44, 37.872), (-122.52, 37.815), (-122.527, 37.75), (-122.36, 37.80), (-122.40, 37.83), (-122.47, 37.835), (-122.33, 37.75),
                 (-122.30, 37.748), (-122.25, 37.695)]:   # bay round Alameda and OAK, San Leandro Bay, the estuary
    x, y = px(*P(lon, lat)); x, y = int(x), int(y)
    if 0 <= x < MW*SS and 0 <= y < MH*SS: SEEDS.append((x, y)); SEEDLL.append((lon, lat))
# the sea: everything reachable from the seeds without crossing the coastline (runs of open pixels in each row, joined where they touch the row above)
def flood(A, seeds):
    op = A == 128; par, runs, prev = [], [], []
    def find(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for y in range(op.shape[0]):
        e = np.flatnonzero(np.diff(np.concatenate(([False], op[y], [False])).view(np.int8))).tolist(); cur = []; k = 0
        for x0, x1 in zip(e[::2], e[1::2]):
            i = len(par); par.append(i); cur.append((x0, x1, i))
            while k < len(prev) and prev[k][1] <= x0: k += 1
            q = k
            while q < len(prev) and prev[q][0] < x1:
                r, t = find(prev[q][2]), find(i)
                if r != t: par[max(r, t)] = min(r, t)
                q += 1
        runs.append(cur); prev = cur
    at = lambda lon, lat: next((find(i) for x, y in [tuple(int(c) for c in px(*P(lon, lat)))] for x0, x1, i in runs[y] if x0 <= x < x1), None)
    dry = {n: at(*q) for n, q in DRY.items()}; want = set()
    for (x, y), ll in zip(seeds, SEEDLL):
        c = next((find(i) for x0, x1, i in runs[y] if x0 <= x < x1), None); bad = [n for n, d_ in dry.items() if d_ == c and c is not None]
        if bad: print(' a sea seed is on land', ll, bad)
        elif c is not None: want.add(c)
    F = np.zeros_like(op)
    for y, cur in enumerate(runs):
        for x0, x1, i in cur:
            if find(i) in want: F[y, x0:x1] = True
    return F
A = np.array(L); A[flood(A, SEEDS)] = 0; land = (A > 0).astype(np.uint8)*255
land[A == 255] = 255
Lm = Image.fromarray(land); d = ImageDraw.Draw(Lm)
# San Leandro Bay has no coastline in OSM, only its outline as a bay (tools/fetch_alameda.py): cut it out of the land
for o, i, t in areas(load('bay')):
    if t.get('name') in ('San Leandro Bay', 'Bolinas Lagoon', 'Richardson Bay', 'San Rafael Bay', 'Lake Merritt'): fill(d, o, i, 0, bg=255)
for o, i, t in areas(load('piers')):
    fill(d, o, i, 255, bg=255)
for el in load('piers'):
    if el['type'] == 'way' and el['nodes'][0] != el['nodes'][-1]:
        g = geom(el); w = 1.2
        try: w = max(0.4, float(el.get('tags', {}).get('width', '12').split()[0])/10)
        except: pass
        if len(g) > 1: d.line([px(*p) for p in g], fill=255, width=int(w*SS))
lake = Image.new('L', (MW*SS, MH*SS), 0); dl = ImageDraw.Draw(lake)
for o, i, t in areas(load('water')):
    if t.get('water') in ('bay', 'lagoon_sea', 'harbour', 'river', 'canal') or t.get('natural') == 'bay': continue
    fill(dl, o, i, 255)
LAND = np.array(Lm)
LAKE = np.array(lake)
LAKE[LAND == 0] = 0

# ---------------- green / sand / wood
print('surface masks')
grass = Image.new('L', (MW*SS, MH*SS), 0); dg = ImageDraw.Draw(grass)
wood = Image.new('L', (MW*SS, MH*SS), 0); dw = ImageDraw.Draw(wood)
scrub = Image.new('L', (MW*SS, MH*SS), 0); dsc = ImageDraw.Draw(scrub)
sand = Image.new('L', (MW*SS, MH*SS), 0); ds = ImageDraw.Draw(sand)
garr = list(areas(load('green')))
garr.sort(key=lambda a: -sum(abs(sum(r[k][0]*r[k-1][1]-r[k-1][0]*r[k][1] for k in range(len(r)))) for r in a[0]))  # big first
for o, i, t in garr:
    if t.get('natural') in ('wood',) or t.get('landuse') == 'forest': fill(dw, o, i, 255)
    elif t.get('natural') in ('scrub', 'grassland', 'heath'): fill(dsc, o, i, 255)
    else: fill(dg, o, i, 255)
for o, i, t in areas(load('sand')): fill(ds, o, i, 255)
def trim(im): return np.array(im.filter(ImageFilter.MinFilter(3)))   # 5 m off every edge
G = trim(grass); W_ = trim(wood); SC = trim(scrub); SA = np.array(sand)

# ---------------- roads (also rasterised so trees avoid them)
print('roads')
CLS = {'motorway':0,'trunk':1,'primary':2,'secondary':3,'tertiary':4,'unclassified':5,'residential':5,'living_street':6,'service':7,'pedestrian':8,
       'motorway_link':9,'trunk_link':10,'primary_link':10,'secondary_link':10,'tertiary_link':10}
DEFLANES = {0:3,1:2,2:2,3:2,4:2,5:2,6:1,7:1,8:1,9:1,10:1}
roadImg = Image.new('L', (MW*SS, MH*SS), 0); dr = ImageDraw.Draw(roadImg)
fwyImg = Image.new('L', (MW*SS, MH*SS), 0); dfw = ImageDraw.Draw(fwyImg)
nid = {}; nodes = []; ways = []; names = ['']; nameIdx = {'': 0}
def nodeIndex(i, p):
    if i not in nid: nid[i] = len(nodes); nodes.append(p)
    return nid[i]
inb = lambda p: TX0-40 < p[0] < TX1+40 and TZ0-40 < p[1] < TZ1+40
for el in load('roads'):
    t = el.get('tags', {}); h = t.get('highway')
    if h not in CLS or 'geometry' not in el: continue
    if h == 'service' and t.get('service') in ('parking_aisle', 'driveway', 'drive-through', 'emergency_access'): continue
    if t.get('area') == 'yes': continue
    g = geom(el)
    if not any(inb(p) for p in g): continue
    c = CLS[h]
    ow = t.get('oneway', 'no'); oneway = ow in ('yes', '1', 'true', '-1') or t.get('junction') in ('roundabout', 'circular') or c in (0, 9)
    ids = el['nodes']
    if ow == '-1': ids = ids[::-1]; g = g[::-1]
    br = t.get('bridge', 'no') not in ('no',); tun = t.get('tunnel', 'no') not in ('no',) or t.get('covered') == 'yes'
    nm = t.get('name', '') or t.get('ref', '')
    big = br and (('Golden Gate Bridge' in nm) or ('Bay Bridge' in nm) or ('Bay Bridge' in t.get('official_name', '')) or ('Bay Bridge' in t.get('bridge:name', '')) or ('Golden Gate' in t.get('bridge:name', '')))
    try: lanes = int(str(t.get('lanes', '')).split(';')[0])
    except: lanes = DEFLANES[c] * (1 if oneway else (2 if c <= 4 else 1))
    if not oneway and lanes < 2 and c <= 5: lanes = 2
    try: layer = int(float(t.get('layer', '0')))
    except: layer = 0
    if nm not in nameIdx: nameIdx[nm] = len(names); names.append(nm)
    flags = (1 if oneway else 0) | (2 if br else 0) | (4 if tun else 0) | (8 if big else 0)
    ins = [inside(*p) for p in g]; run = []
    for k in range(len(g)+1):
        if k < len(g) and ins[k]: run.append(k); continue
        if len(run) >= 2:
            rg = [g[q] for q in run]
            ways.append((c, flags, layer, min(lanes, 12), nameIdx[nm], [nodeIndex(ids[q], g[q]) for q in run]))
            if not tun:
                w = lanes*0.33 + (0.5 if c in (2, 3, 4, 5) else 0.2) + 0.7
                dr.line([px(*p) for p in rg], fill=255, width=max(1, int(w*SS)))
                if c in (0, 1, 9, 10): dfw.line([px(*p) for p in rg], fill=255, width=max(1, int(w*SS)))
        run = []
print(' ways', len(ways), 'nodes', len(nodes))
# find the big-bridge ways by name (name-based check above) and report
ROAD = np.array(roadImg)
# freeway verges and interchange infields: landscaped (grass, shrubs, trees) like Caltrans planting along SF freeways
VERGE = np.array(fwyImg.filter(ImageFilter.MaxFilter(9)))  # about 20 m either side

# ---------------- buildings
print('buildings')
EXCL = [(37.78975, -122.39687, 4.6), (37.79518, -122.40279, 4.0), (37.80239, -122.40582, 1.8), (37.80294, -122.44843, 4.6),
        (37.75523, -122.45285, 4.5), (37.77859, -122.38927, 12.5), (37.77055, -122.50870, 1.6), (37.77927, -122.41924, 3.2), (37.79554, -122.39348, 3.0)]
EXCL = [(*P(lo, la), r) for la, lo, r in EXCL]
KIND = {}
for k in ('house', 'residential', 'apartments', 'terrace', 'detached', 'semidetached_house', 'dormitory', 'bungalow'): KIND[k] = 1
for k in ('commercial', 'office', 'retail', 'hotel', 'supermarket', 'mall'): KIND[k] = 2
for k in ('industrial', 'warehouse', 'shed', 'garage', 'garages', 'hangar', 'storage_tank', 'service', 'parking', 'carport', 'roof'): KIND[k] = 3
for k in ('terminal', 'church', 'cathedral', 'school', 'public', 'civic', 'government', 'hospital', 'university', 'college', 'train_station', 'transportation', 'museum', 'chapel', 'temple', 'synagogue', 'fire_station', 'stadium'): KIND[k] = 4
def pnum(v):
    if v is None: return None
    v = str(v).strip().lower().replace(',', '.')
    m = re.match(r'^([\d.]+)\s*(m|meters?|ft|feet|\'|")?', v)
    if not m: return None
    try: n = float(m.group(1))
    except: return None
    if m.group(2) in ('ft', 'feet', "'"): n *= 0.3048
    return n
def simplify(r, tol):   # Douglas-Peucker
    n = len(r)
    if n < 4: return r
    keep = [False]*n; keep[0] = keep[-1] = True; st = [(0, n-1)]
    while st:
        i, j = st.pop()
        if j - i < 2: continue
        ax, az = r[i][0], r[i][1]; dx, dz = r[j][0]-ax, r[j][1]-az; L = math.hypot(dx, dz); m, q = 0, 0
        for k in range(i+1, j):
            u, v = r[k][0]-ax, r[k][1]-az; d_ = math.hypot(u, v) if L < 1e-6 else abs(dx*v-dz*u)/L
            if d_ > m: m, q = d_, k
        if m > tol: keep[q] = True; st.append((i, q)); st.append((q, j))
    return [p for p, k in zip(r, keep) if k]
# reading the building files is the slow part: the result is kept next to them and reused while they, and the border, stay the same
FNS = sorted(glob.glob(os.path.join(RAW, 'bld_*.json')))
BK = hashlib.md5(repr([(os.path.basename(f), os.path.getsize(f)) for f in FNS] + BORDER + EXCL + [TX0, TX1, TZ0, TZ1, 'v2']).encode()).hexdigest()[:12]
BC = os.path.join(RAW, 'cache_bld_%s.pkl' % BK)
if os.path.exists(BC): B, stats, bldImg = pickle.load(open(BC, 'rb'))
else:
    bldImg = Image.new('L', (MW*SS, MH*SS), 0); db = ImageDraw.Draw(bldImg)
    seen = set(); B = []; stats = {'h': 0, 'lv': 0, 'def': 0}
    for fn in FNS:
        els = json.load(open(fn, encoding='utf-8'))['elements']
        for el in els:
            key = (el['type'], el['id'])
            if key in seen: continue
            seen.add(key)
            t = el.get('tags', {})
            if 'building' not in t or t.get('building') in ('no', 'construction') and 'height' not in t: continue
            rings = [o for o in next(areas([el]), ([], [], {}))[0]]
            for r in rings:
                if len(r) < 4: continue
                if r[0] == r[-1]: r = r[:-1]
                cx = sum(p[0] for p in r)/len(r); cz = sum(p[1] for p in r)/len(r)
                if not (TX0+2 < cx < TX1-2 and TZ0+2 < cz < TZ1-2) or not inside(cx, cz): continue
                if any(math.hypot(cx-ex, cz-ez) < er for ex, ez, er in EXCL): continue
                r = simplify(r + [r[0]], 0.04)[:-1]
                if len(r) < 3: continue
                r = r[:250]
                area = 0.5*sum(r[k][0]*r[k-1][1]-r[k-1][0]*r[k][1] for k in range(len(r)))
                if abs(area) < 0.04: continue
                if abs(area) < 0.24 and not (-770 < cx < 700 and -700 < cz < 690): continue   # garden sheds outside San Francisco
                sx = max(p[0] for p in r)-min(p[0] for p in r); sz = max(p[1] for p in r)-min(p[1] for p in r)
                if max(sx, sz) > 60 and abs(area) < 0.05*sx*sz: continue   # a broken outline: a long sliver across the map
                if area < 0: r = r[::-1]   # consistent winding
                bt = t.get('building', 'yes'); kind = KIND.get(bt, 0)
                hgt = pnum(t.get('height')) or pnum(t.get('building:height'))
                mh = pnum(t.get('min_height')) or 0
                if hgt: stats['h'] += 1
                else:
                    lv = pnum(t.get('building:levels'))
                    if lv: hgt = lv*3.2 + 1.5; stats['lv'] += 1
                    else:
                        stats['def'] += 1
                        hgt = {1: 9.5, 2: 12, 3: 6, 4: 13}.get(kind, 9) * (0.8 + 0.4*random.random())
                        if bt in ('shed', 'garage', 'carport', 'roof', 'garages'): hgt = 3.5
                if bt == 'roof' and not mh: mh = max(0, hgt-1.2)
                hgt = max(2.5, min(hgt, 330)); mh = min(mh, hgt-0.5)
                if kind == 0:
                    kind = 1 if hgt < 16 and abs(area) < 3.5 else (2 if hgt >= 16 else 0)
                B.append((r, hgt, mh, kind))
                db.polygon([px(*p) for p in r], fill=255)
    print(' buildings', len(B), stats)
    pickle.dump((B, stats, bldImg), open(BC, 'wb'), 4)
BLD = np.array(bldImg)

# ---------------- airport (Oakland International): runways, taxiways, aprons, gates; the airfield between them is grass
print('airport')
AERO = {'rw': [], 'tw': [], 'ap': [], 'gate': [], 'park': [], 'stand': [], 'jb': []}
aeroImg = Image.new('L', (MW*SS, MH*SS), 0); da = ImageDraw.Draw(aeroImg)
adImg = Image.new('L', (MW*SS, MH*SS), 0); dad = ImageDraw.Draw(adImg)
rp = lambda g: [[round(x, 2), round(z, 2)] for x, z in g]
for el in load('aero'):
    t = el.get('tags', {}); a = t.get('aeroway')
    if el['type'] == 'node':
        x, z = P(el['lon'], el['lat'])
        if inside(x, z) and a in ('gate', 'parking_position'): AERO['gate' if a == 'gate' else 'park'].append({'p': [round(x, 2), round(z, 2)], 'r': t.get('ref', '')})
        continue
    closed = el['type'] == 'way' and len(el.get('nodes', [])) > 3 and el['nodes'][0] == el['nodes'][-1]
    if a == 'aerodrome':
        for o, i, _ in areas([el]): fill(dad, o, i, 255)
        continue
    g = geom(el)
    if el['type'] == 'way' and (len(g) < 2 or not any(inside(*q) for q in g)): continue
    w = pnum(t.get('width'))
    if a in ('parking_position', 'jet_bridge') and not closed:   # stand lines (where the nose wheel goes), jet bridges
        AERO['stand' if a == 'parking_position' else 'jb'].append({'r': t.get('ref', ''), 'p': rp(g)}); continue
    if a == 'runway' and not closed:
        w = (w or 45)/10; AERO['rw'].append({'r': t.get('ref', ''), 'w': round(w, 2), 'p': rp(g)}); da.line([px(*q) for q in g], fill=255, width=int(w*SS))
    elif a in ('taxiway', 'taxilane') and not closed:
        w = (w or (23 if a == 'taxiway' else 15))/10; AERO['tw'].append({'r': t.get('ref', ''), 'w': round(w, 2), 'p': rp(g)}); da.line([px(*q) for q in g], fill=255, width=int(w*SS))
    elif a in ('apron', 'runway', 'taxiway', 'helipad') and (closed or el['type'] == 'relation'):
        for o, i, _ in areas([el]):
            fill(da, o, i, 255)
            for r in o:
                if len(r) > 2 and any(inside(*q) for q in r): AERO['ap'].append(rp(simplify(r + [r[0]], 0.15)))
AEROM = np.array(aeroImg); AD = np.array(adImg)
AD[INB == 0] = 0
print(' runways', len(AERO['rw']), 'taxiways', len(AERO['tw']), 'aprons', len(AERO['ap']), 'gates', len(AERO['gate']))
ROAD = np.maximum(ROAD, AEROM)
G[(AD > 0) & (AEROM == 0) & (BLD == 0) & (ROAD == 0)] = 255   # airfield grass
vg = (VERGE > 0) & (ROAD == 0) & (BLD == 0) & (INB > 0) & (LAND > 128) & (LAKE == 0) & (SA == 0)
# keep a narrow paved shoulder next to the freeway itself
vg &= ~(np.array(fwyImg.filter(ImageFilter.MaxFilter(5))) > 0)
print(' verge px', int(vg.sum()))
G[vg] = 255; SC[vg & (np.array(Image.fromarray((VERGE>0).astype(np.uint8)*255).resize((MW*SS//8, MH*SS//8)).resize((MW*SS, MH*SS))) > 0)] = 0
VG = vg

# ---------------- downsample masks and write PNGs
def down(a): return np.array(Image.fromarray(a).resize((MW, MH), Image.BOX))
landD, lakeD = down(LAND), down(LAKE)
grassD, woodD, scrubD, sandD = down(G), down(W_), down(SC), down(SA)
grassD[landD < 40] = 0; woodD[landD < 40] = 0; sandD[landD < 40] = 0
inbD = down(INB); inbD = np.where(inbD > 127, 255, 96).astype(np.uint8)
Image.fromarray(np.dstack([landD, grassD, sandD, inbD]), 'RGBA').save(os.path.join(OUT, 'maskA.png'), optimize=True)
Image.fromarray(np.dstack([woodD, scrubD, lakeD])).save(os.path.join(OUT, 'maskB.png'), optimize=True)

half = lambda a: np.array(Image.fromarray(a).resize((MW//2, MH//2), Image.BOX))
Image.fromarray(np.dstack([half(a) for a in (landD, grassD, sandD, inbD)]), 'RGBA').save(os.path.join(OUT, 'maskAs.png'), optimize=True)
Image.fromarray(np.dstack([half(a) for a in (woodD, scrubD, lakeD)])).save(os.path.join(OUT, 'maskBs.png'), optimize=True)

# ---------------- elevation (Terrarium z13 tiles)
print('elevation')
Z = 13
tiles = {}
for fn in glob.glob(os.path.join(RAW, 'dem', '*.png')):
    x, y = map(int, os.path.basename(fn)[:-4].split('_'))
    a = np.array(Image.open(fn).convert('RGB')).astype(np.float64)
    tiles[(x, y)] = a[:, :, 0]*256 + a[:, :, 1] + a[:, :, 2]/256 - 32768
xs = sorted({k[0] for k in tiles}); ys = sorted({k[1] for k in tiles})
mos = np.zeros((len(ys)*256, len(xs)*256))
for (x, y), a in tiles.items(): mos[(y-ys[0])*256:(y-ys[0]+1)*256, (x-xs[0])*256:(x-xs[0]+1)*256] = a
def demAt(lon, lat):
    n = 2**Z; fx = (lon+180)/360*n; r = np.radians(lat); fy = (1-np.log(np.tan(r)+1/np.cos(r))/np.pi)/2*n
    u = (fx - xs[0])*256 - 0.5; v = (fy - ys[0])*256 - 0.5
    u = np.clip(u, 0, mos.shape[1]-1.001); v = np.clip(v, 0, mos.shape[0]-1.001)
    iu, iv = u.astype(int), v.astype(int); tu, tv = u-iu, v-iv
    return (mos[iv, iu]*(1-tu)+mos[iv, iu+1]*tu)*(1-tv) + (mos[iv+1, iu]*(1-tu)+mos[iv+1, iu+1]*tu)*tv
RES = 3
NX, NZ = MW//RES, MH//RES
gx = TX0 + np.arange(NX+1)*RES; gz = TZ0 + np.arange(NZ+1)*RES
XX, ZZ = np.meshgrid(gx, gz)
lon, lat = LON0 + XX/KX, LAT0 - ZZ/KZ
H = demAt(lon, lat)/10.0      # units
# land at vertex: any land within ~1.5 units
landBig = np.array(Image.fromarray(landD).filter(ImageFilter.MaxFilter(5)))
iu = np.clip((XX-TX0).astype(int), 0, MW-1); iv = np.clip((ZZ-TZ0).astype(int), 0, MH-1)
lv = landBig[iv, iu] > 60
H = np.where(lv, np.maximum(H, 0.25), np.minimum(H, -0.6))
# flatten lakes to their median surface
lk = lakeD[iv, iu] > 128
H = np.where(lk, H - 0.15, H)
Hi = np.clip(np.round(H*100), -32000, 32000).astype(np.int16)   # centi-units (10 cm)
Hi.tofile(os.path.join(OUT, 'height.bin'))
print(' height grid', Hi.shape, 'max', H.max())

# ---------------- backdrop: wider, lower-resolution terrain of the surrounding Bay Area
print('backdrop')
BZ = 10
bt = {}
for fn in glob.glob(os.path.join(RAW, 'dem10', '*.png')):
    x, y = map(int, os.path.basename(fn)[:-4].split('_'))
    a = np.array(Image.open(fn).convert('RGB')).astype(np.float64)
    bt[(x, y)] = a[:, :, 0]*256 + a[:, :, 1] + a[:, :, 2]/256 - 32768
bxs = sorted({k[0] for k in bt}); bys = sorted({k[1] for k in bt})
bm = np.zeros((len(bys)*256, len(bxs)*256))
for (x, y), a in bt.items(): bm[(y-bys[0])*256:(y-bys[0]+1)*256, (x-bxs[0])*256:(x-bxs[0]+1)*256] = a
BX0, BX1, BZ0, BZ1, BR = -3200, 4400, -4400, 3600, 20
bgx = BX0 + np.arange((BX1-BX0)//BR+1)*BR; bgz = BZ0 + np.arange((BZ1-BZ0)//BR+1)*BR
BXX, BZZ = np.meshgrid(bgx, bgz); blon, blat = LON0+BXX/KX, LAT0-BZZ/KZ
n = 2**BZ; fx = (blon+180)/360*n; r = np.radians(blat); fy = (1-np.log(np.tan(r)+1/np.cos(r))/np.pi)/2*n
u = np.clip((fx-bxs[0])*256-0.5, 0, bm.shape[1]-1.001); v = np.clip((fy-bys[0])*256-0.5, 0, bm.shape[0]-1.001)
iu2, iv2 = u.astype(int), v.astype(int); tu, tv = u-iu2, v-iv2
BH = (bm[iv2, iu2]*(1-tu)+bm[iv2, iu2+1]*tu)*(1-tv) + (bm[iv2+1, iu2]*(1-tu)+bm[iv2+1, iu2+1]*tu)*tv
BH = np.where(BH > 1.2, BH/10.0, -3.0)
np.clip(np.round(BH*100), -32000, 32000).astype(np.int16).tofile(os.path.join(OUT, 'backdrop.bin'))

# ---------------- write buildings
print('write buildings')
cnt = np.array([len(b[0]) for b in B], np.uint8)
hh = np.array([round(b[1]*10) for b in B], np.uint16)
mh = np.array([round(b[2]*10) for b in B], np.uint16)
kd = np.array([b[3] for b in B], np.uint8)
vs = fx16([c for b in B for p in b[0] for c in p]); st = np.concatenate([[0], np.cumsum(cnt.astype(np.int64))])
base = np.array([[vs[a:b, 0].min()//16, vs[a:b, 1].min()//16] for a, b in zip(st[:-1], st[1:])], np.int32)
off = vs - np.repeat(base, cnt, axis=0)*16
assert off.min() >= 0 and off.max() < 32767
def split(a): a = a.astype('<u2').reshape(-1); return (a & 255).astype(np.uint8).tobytes() + (a >> 8).astype(np.uint8).tobytes()   # low bytes, then high bytes: packs smaller
with open(os.path.join(OUT, 'bld.bin'), 'wb') as f:
    f.write(struct.pack('<II', len(B), len(vs)))
    f.write(split(base.astype(np.int16).view(np.uint16))); f.write(split(off)); f.write(split(hh)); f.write(split(mh)); f.write(cnt.tobytes()); f.write(kd.tobytes())

# ---------------- write roads
print('write roads')
refs = np.array([r for w in ways for r in w[5]], np.uint32)
rs = np.cumsum([0]+[len(w[5]) for w in ways])[:-1].astype(np.uint32)
with open(os.path.join(OUT, 'roads.bin'), 'wb') as f:
    f.write(struct.pack('<III', len(ways), len(nodes), len(refs)))
    f.write(fx16(nodes).astype('<i4').tobytes()); f.write(refs.tobytes()); f.write(rs.tobytes())
    f.write(np.array([len(w[5]) for w in ways], np.uint16).tobytes()); f.write(np.array([w[4] for w in ways], np.uint16).tobytes())
    f.write(np.array([w[0] for w in ways], np.uint8).tobytes()); f.write(np.array([w[1] for w in ways], np.uint8).tobytes())
    f.write(np.array([w[2]+128 for w in ways], np.uint8).tobytes()); f.write(np.array([w[3] for w in ways], np.uint8).tobytes())

# ---------------- park paths, courts, fields and playgrounds: thin things the 10 m masks cannot hold, drawn as their own shapes near the player
PK = ((G > 0) | (W_ > 0) | (SC > 0) | (SA > 0)) & (INB > 0) & (LAND > 128)
def inPark(x, z):
    u, v = int((x-TX0)*SS), int((z-TZ0)*SS)
    return 0 <= u < MW*SS and 0 <= v < MH*SS and PK[v, u] and not ROAD[v, u] and not BLD[v, u] and not LAKE[v, u]
PATHS = []
def dense(g, step=0.8):
    out = [g[0]]
    for a, b in zip(g, g[1:]):
        n = max(1, int(math.hypot(b[0]-a[0], b[1]-a[1])/step))
        out += [(a[0]+(b[0]-a[0])*k/n, a[1]+(b[1]-a[1])*k/n) for k in range(1, n+1)]
    return out
for el in load('paths'):
    t = el.get('tags', {})
    if t.get('footway') in ('sidewalk', 'crossing', 'traffic_island') or t.get('tunnel', 'no') != 'no' or t.get('indoor') == 'yes' or t.get('bridge', 'no') != 'no' or t.get('area') == 'yes': continue
    g = geom(el)
    if len(g) < 2: continue
    kd_ = 1 if t.get('surface') in ('asphalt', 'concrete', 'paved', 'paving_stones', 'bricks') or t.get('highway') == 'cycleway' else 0
    if t.get('highway') in ('path', 'track') and not t.get('surface'): kd_ = 0
    elif not t.get('surface'): kd_ = 1
    w = {'track': 0.28, 'cycleway': 0.3, 'path': 0.14}.get(t.get('highway'), 0.2)
    run = []
    for q in dense(g) + [None]:
        if q and inPark(*q): run.append(q); continue
        if len(run) > 3:
            r = simplify(run, 0.05); PATHS.append((kd_, w, r))
        run = []
KP = {'tennis': 1, 'basketball': 2, 'soccer': 3, 'american_football': 3, 'football': 3, 'multi': 3, 'baseball': 4, 'softball': 4}
PITCH = []
for o, i, t in areas(load('green')):
    k = 9 if t.get('leisure') == 'playground' else KP.get(str(t.get('sport', '')).split(';')[0], 5) if t.get('leisure') == 'pitch' else 0
    if not k: continue
    for r in o:
        if len(r) < 4 or not all(inside(*q) for q in r): continue
        r = simplify(r, 0.06)[:-1]
        if 3 <= len(r) <= 60: PITCH.append((k, r))
print(' park paths', len(PATHS), sum(len(p[2]) for p in PATHS), 'pitches', len(PITCH))
with open(os.path.join(OUT, 'parks.bin'), 'wb') as f:
    al = [(p[0], round(p[1]*100), p[2]) for p in PATHS] + [(16+k, 0, r) for k, r in PITCH]
    f.write(struct.pack('<II', len(al), sum(len(a[2]) for a in al)))
    f.write(fx16([c for a in al for p in a[2] for c in p]).astype('<i4').tobytes()); f.write(np.array([len(a[2]) for a in al], np.uint16).tobytes())
    f.write(np.array([a[0] for a in al], np.uint8).tobytes()); f.write(np.array([a[1] for a in al], np.uint8).tobytes())

# generated trees keep off the paths and courts (cells of 0.4 units)
NOPL = set()
for _, w, r in PATHS:
    for x, z in dense(r, 0.3):
        i, j = int(x/0.4), int(z/0.4)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1): NOPL.add((i+di, j+dj))
pim = Image.new('L', (MW*SS, MH*SS), 0); pdr = ImageDraw.Draw(pim)
for k, r in PITCH: pdr.polygon([px(*q) for q in r], fill=1, outline=1)
PITM = np.array(pim); del pim

# ---------------- trees: mapped street trees + generated trees in woods and parks
print('trees')
free = lambda x, z: True
def ok(x, z, s=SS):
    u, v = int((x-TX0)*s), int((z-TZ0)*s)
    if not (0 <= u < MW*s and 0 <= v < MH*s): return False
    return INB[v, u] > 0 and LAND[v, u] > 128 and LAKE[v, u] == 0 and ROAD[v, u] == 0 and BLD[v, u] == 0 and SA[v, u] == 0 and AD[v, u] == 0 and PITM[v, u] == 0 and (int(x/0.4), int(z/0.4)) not in NOPL
T = []
for el in load('trees'):
    x, z = P(el['lon'], el['lat'])
    u, v = int((x-TX0)*SS), int((z-TZ0)*SS)
    if 0 <= u < MW*SS and 0 <= v < MH*SS and INB[v, u] > 0 and LAND[v, u] > 128 and BLD[v, u] == 0 and LAKE[v, u] == 0: T.append((x, z, 0))
nst = len(T)
ys_, xs_ = np.nonzero(W_[::2, ::2] > 128)
for k in np.random.default_rng(3).permutation(len(xs_)):
    if len(T) > nst + 110000: break
    x, z = TX0 + xs_[k] + random.random(), TZ0 + ys_[k] + random.random()
    if random.random() < 0.55 and ok(x, z): T.append((x, z, 1))
ys_, xs_ = np.nonzero(G[::2, ::2] > 128)
for k in np.random.default_rng(4).permutation(len(xs_)):
    if len(T) > nst + 150000: break
    x, z = TX0 + xs_[k] + random.random(), TZ0 + ys_[k] + random.random()
    if random.random() < 0.03 and ok(x, z): T.append((x, z, 2))
# Golden Gate Park and the Presidio are planted forests: far more trees than an ordinary city park
im = Image.new('L', (MW, MH), 0); dr = ImageDraw.Draw(im)
for o, i, t in areas(load('green')):
    if t.get('name') in ('Golden Gate Park', 'Presidio of San Francisco', 'The Presidio', 'Presidio'):
        for r in o:
            if len(r) > 2: dr.polygon([(x-TX0, z-TZ0) for x, z in r], fill=255)
ys_, xs_ = np.nonzero(np.array(im))
print(' planted parks cells', len(xs_))
for k in np.random.default_rng(7).permutation(len(xs_))[:60000]:
    x, z = TX0 + xs_[k] + random.random(), TZ0 + ys_[k] + random.random()
    # groves and clearings
    if math.sin(x*0.11+1.3)*math.cos(z*0.13)+0.6*math.sin(x*0.27+z*0.21) > -0.15 and random.random() < 0.3 and ok(x, z): T.append((x, z, 1))
ys_, xs_ = np.nonzero(SC[::2, ::2] > 128)
for k in np.random.default_rng(5).permutation(len(xs_)):
    x, z = TX0 + xs_[k] + random.random(), TZ0 + ys_[k] + random.random()
    if random.random() < 0.02 and ok(x, z): T.append((x, z, 3))
ys_, xs_ = np.nonzero(VG[::2, ::2])
for k in np.random.default_rng(6).permutation(len(xs_)):
    x, z = TX0 + xs_[k] + random.random(), TZ0 + ys_[k] + random.random()
    if random.random() < 0.05 and ok(x, z): T.append((x, z, 2 if random.random() < 0.55 else 3))
print(' trees', len(T), 'mapped', nst)
with open(os.path.join(OUT, 'trees.bin'), 'wb') as f:
    f.write(struct.pack('<I', len(T)))
    f.write(np.round((np.array([t[:2] for t in T]) - (TX0, TZ0))*13).astype('<u2').tobytes()); f.write(np.array([t[2] for t in T], np.uint8).tobytes())

# ---------------- rail lines (cable cars, streetcars)
rail = []
for el in load('rail'):
    t = el.get('tags', {}); g = geom(el)
    if len(g) < 2 or not any(inb(p) for p in g): continue
    runs, cur = [], []
    for p in g:
        if inside(*p): cur.append(p)
        else:
            if len(cur) > 1: runs.append(cur)
            cur = []
    if len(cur) > 1: runs.append(cur)
    for g in runs:
        rail.append({'k': t.get('railway'), 'n': t.get('name', ''), 'c': (t.get('cable_tram') in ('yes', 'cable') or t.get('tram') == 'cable_car' or t.get('railway') == 'cable_car' or 'cable' in t.get('name', '').lower() or 'Cable' in t.get('operator', '')),
                     'tun': t.get('tunnel', 'no') != 'no', 'br': t.get('bridge', 'no') != 'no', 'p': [[round(a, 2), round(b, 2)] for a, b in g]})

NAMED = []
def cen(e):   # a node's position, or the middle of a way's outline
    if 'lon' in e: return e['lon'], e['lat']
    if 'center' in e: return e['center']['lon'], e['center']['lat']
    g = e.get('geometry') or [{'lon': 0, 'lat': 0}]
    return sum(q['lon'] for q in g)/len(g), sum(q['lat'] for q in g)/len(g)
def addNamed(els, kind):
    for o, i, t in areas(els):
        nm = t.get('name')
        if not nm: continue
        for r in o:
            if len(r) < 3: continue
            a = abs(0.5*sum(r[k][0]*r[k-1][1]-r[k-1][0]*r[k][1] for k in range(len(r))))
            if a < 3: continue
            if not any(inside(x, z) for x, z in r[::max(1, len(r)//40)]): continue
            rr = simplify(r + [r[0]], 0.6)
            NAMED.append({'n': nm, 'k': kind, 'a': round(a), 'r': [[round(x, 1), round(z, 1)] for x, z in rr]})
addNamed(load('green'), 'park'); addNamed(load('sand'), 'beach'); addNamed(load('water'), 'water'); addNamed(load('piers'), 'pier')
json.dump({'named': NAMED, 'proj': {'lon0': LON0, 'lat0': LAT0, 'kx': KX, 'kz': KZ}, 'ext': [TX0, TX1, TZ0, TZ1], 'res': RES, 'nx': NX, 'nz': NZ,
           'bd': {'ext': [BX0, BX1, BZ0, BZ1], 'res': BR, 'nx': len(bgx)-1, 'nz': len(bgz)-1},
           'fmt': 2, 'names': names, 'rail': rail, 'aero': AERO, 'border': [[round(x, 2), round(z, 2)] for x, z in BORDER],
           'signals': [[round(c[0], 2), round(c[1], 2)] for c in (P(e['lon'], e['lat']) for e in load('signals')) if inside(*c)],
           'police': [{'n': e['tags']['name'], 'p': [round(c[0], 2), round(c[1], 2)]} for e in load('police')
                      for c in [P(*cen(e))] if inside(*c) and re.search('Police Station|Police Department|Highway Patrol', e.get('tags', {}).get('name', '')) and e['type'] != 'relation'],
           'cranes': [[round(c[0], 2), round(c[1], 2)] for c in (P(e['lon'], e['lat']) for e in load('cranes')) if inside(*c)]}, open(os.path.join(OUT, 'meta.json'), 'w'), separators=(',', ':'))
print('done')
