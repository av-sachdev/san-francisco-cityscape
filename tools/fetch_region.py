"""Downloads the OpenStreetMap layers and elevation tiles for the wider map: Marin out to Dogtown,
the East Bay up to San Pablo, and the Peninsula down to San Bruno and SFO.
Run: python -I tools/fetch_region.py <raw folder used by tools/bake.py>
Writes <layer>_<area>.json next to the earlier files (bake.py merges them by id) and more elevation tiles.
Data (c) OpenStreetMap contributors, ODbL; elevation: Terrarium tiles (Mapzen / AWS Open Data)."""
import json, math, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

RAW = sys.argv[1]
AREAS = {'mw': (37.845, -122.730, 37.972, -122.530), 'me': (37.855, -122.535, 37.972, -122.400),
         'eb': (37.780, -122.425, 37.972, -122.210), 'pn': (37.592, -122.530, 37.712, -122.340),
         'mg': (37.812, -122.600, 37.850, -122.528)}   # mg: Rodeo Beach and Fort Cronkhite, between the first map and mw
UA = {'User-Agent': 'city-map-builder/1.0'}
URLS = ['https://overpass-api.de/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter']   # public Overpass servers, two requests at a time each
import threading
SLOT = [threading.Semaphore(2), threading.Semaphore(2)]

def q(ij):
    i, (name, body, bbox) = ij
    fn = os.path.join(RAW, name + '.json')
    if os.path.exists(fn) and os.path.getsize(fn) > 100: return name + ' have'
    ql = '[out:json][timeout:300];(' + body.replace('BB', '%f,%f,%f,%f' % bbox) + ');out body geom;'
    for a in range(8):
        u = (i + a) % 2; url = URLS[u]
        try:
            with SLOT[u]: d = urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode({'data': ql}).encode(), headers=UA), timeout=400).read()
            j = json.loads(d)
            if 'remark' in j and 'error' in j['remark']: raise ValueError(j['remark'][:80])
            open(fn, 'wb').write(d); print(name, len(d), flush=True); time.sleep(1); return name
        except Exception as e:
            print('retry', name, url.split('/')[2], str(e)[:90], flush=True); time.sleep(8 * (a + 1))
    print('FAILED', name, flush=True)

L = {
 'coast': 'way["natural"="coastline"](BB);',
 'water': 'way["natural"="water"](BB);relation["natural"="water"](BB);way["landuse"="reservoir"](BB);',
 'bay': 'way["natural"="bay"](BB);relation["natural"="bay"]["name"!~"San Francisco Bay|San Pablo Bay"](BB);',
 'piers': 'way["man_made"~"^(pier|breakwater|groyne)$"](BB);relation["man_made"="pier"](BB);',
 'sand': 'way["natural"~"^(beach|sand)$"](BB);relation["natural"="beach"](BB);',
 'green': 'way["leisure"~"^(park|golf_course|garden|nature_reserve|pitch|playground|dog_park)$"](BB);relation["leisure"~"^(park|golf_course|garden|nature_reserve)$"](BB);way["landuse"~"^(grass|recreation_ground|cemetery|forest|meadow|village_green)$"](BB);relation["landuse"~"^(cemetery|forest|grass|recreation_ground)$"](BB);way["natural"~"^(wood|scrub|grassland|heath|wetland)$"](BB);relation["natural"~"^(wood|scrub|grassland|heath|wetland)$"](BB);',
 'roads': 'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|service|pedestrian)$"](BB);',
 'rail': 'way["railway"~"^(tram|light_rail|rail|cable_car)$"](BB);',
 'trees': 'node["natural"="tree"](BB);', 'signals': 'node["highway"="traffic_signals"](BB);',
 'police': 'node["amenity"="police"](BB);way["amenity"="police"](BB);',
 'aero': 'way["aeroway"](BB);relation["aeroway"](BB);node["aeroway"~"gate|parking_position|holding_position"](BB);',
}
jobs = []
for a, bb in AREAS.items():
    for n, body in L.items():
        if n == 'aero' and a != 'pn': continue
        jobs.append((n + '_' + a, body, bb))
    S, W, N, E = bb; st = 0.043 if a != 'mw' else 0.07
    ni, nj = math.ceil((N - S) / st), math.ceil((E - W) / st)
    for i in range(ni):
        for j in range(nj):
            jobs.append(('bld_%s_%d_%d' % (a, i, j), 'way["building"](BB);relation["building"](BB);',
                         (S + (N - S) * i / ni, W + (E - W) * j / nj, S + (N - S) * (i + 1) / ni, W + (E - W) * (j + 1) / nj)))
AREAS['sf'] = (37.700, -122.525, 37.860, -122.180)
for a, bb in AREAS.items(): jobs.append(('paths_' + a, 'way["highway"~"^(footway|path|cycleway|track|bridleway)$"]["footway"!~"sidewalk|crossing"](BB);', bb))
print(len(jobs), 'layers')

Z = 13
tx = lambda lon: int((lon + 180) / 360 * 2 ** Z)
ty = lambda lat: int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * 2 ** Z)
def dem(k):
    x, y = k; fn = os.path.join(RAW, 'dem', '%d_%d.png' % k)
    if os.path.exists(fn): return
    d = urllib.request.urlopen(urllib.request.Request('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (Z, x, y), headers=UA), timeout=60).read()
    open(fn, 'wb').write(d)
with ThreadPoolExecutor(6) as p: list(p.map(dem, [(x, y) for x in range(tx(-122.735), tx(-122.17) + 1) for y in range(ty(37.978), ty(37.585) + 1)]))
print('elevation done', flush=True)
with ThreadPoolExecutor(4) as p: list(p.map(q, enumerate(jobs)))
print('done')
