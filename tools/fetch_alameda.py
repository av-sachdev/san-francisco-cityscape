"""Downloads the OpenStreetMap layers and elevation tiles for Alameda, Bay Farm Island and Oakland
International Airport (OAK), the part of the map added south-east of West Oakland.
Run: python -I tools/fetch_alameda.py <raw folder used by tools/bake.py>
Writes <name>_a.json files next to the San Francisco ones (bake.py merges them) plus aero_a.json
(runways, taxiways, aprons, terminals, gates) and the extra z13 elevation tiles in <raw>/dem.
Data (c) OpenStreetMap contributors, ODbL; elevation: Terrarium tiles (Mapzen / AWS Open Data)."""
import json, math, os, sys, time, urllib.parse, urllib.request

RAW = sys.argv[1]
S, W, N, E = 37.688, -122.345, 37.800, -122.180
UA = {'User-Agent': 'sf-explorer-map-builder/1.0'}
URLS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
        'https://overpass.private.coffee/api/interpreter']


def q(name, body, bbox=(S, W, N, E)):
    fn = os.path.join(RAW, name + '.json')
    if os.path.exists(fn) and os.path.getsize(fn) > 100:
        print('have', name)
        return
    b = '%f,%f,%f,%f' % bbox
    ql = '[out:json][timeout:300];(' + body.replace('BB', b) + ');out body geom;'
    for attempt in range(5):
        for url in URLS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': ql}).encode(), headers=UA)
                d = urllib.request.urlopen(req, timeout=400).read()
                json.loads(d)
                open(fn, 'wb').write(d)
                print(name, len(d))
                time.sleep(2)
                return
            except Exception as e:
                print('retry', name, url, e)
        time.sleep(20 * (attempt + 1))
    raise SystemExit('failed ' + name)


q('coast_a', 'way["natural"="coastline"](BB);')
q('water_a', 'way["natural"="water"](BB);relation["natural"="water"](BB);way["landuse"="reservoir"](BB);way["water"](BB);')
q('piers_a', 'way["man_made"="pier"](BB);relation["man_made"="pier"](BB);way["man_made"="breakwater"](BB);way["man_made"="groyne"](BB);')
q('sand_a', 'way["natural"="beach"](BB);relation["natural"="beach"](BB);way["natural"="sand"](BB);')
q('green_a', 'way["leisure"~"park|golf_course|garden|nature_reserve|pitch|playground|dog_park"](BB);relation["leisure"~"park|golf_course|garden|nature_reserve"](BB);way["landuse"~"grass|recreation_ground|cemetery|forest|meadow|village_green"](BB);relation["landuse"~"cemetery|forest|grass|recreation_ground"](BB);way["natural"~"wood|scrub|grassland|heath|wetland"](BB);relation["natural"~"wood|scrub|grassland|heath|wetland"](BB);')
q('roads_a', 'way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|service|pedestrian)$"](BB);')
q('rail_a', 'way["railway"~"^(tram|light_rail|rail|cable_car)$"](BB);')
q('trees_a', 'node["natural"="tree"](BB);')
q('signals_a', 'node["highway"="traffic_signals"](BB);')
q('police_a', 'node["amenity"="police"](BB);way["amenity"="police"](BB);')
q('cranes_a', 'way["man_made"="crane"](BB);node["man_made"="crane"](BB);')
q('bay_a', 'way["natural"="bay"](BB);relation["natural"="bay"](BB);')
q('aero_a', 'way["aeroway"](BB);relation["aeroway"](BB);node["aeroway"~"gate|parking_position|holding_position"](BB);')
for i in range(2):
    for j in range(3):
        bb = (S + (N - S) * i / 2, W + (E - W) * j / 3, S + (N - S) * (i + 1) / 2, W + (E - W) * (j + 1) / 3)
        q('bld_a_%d_%d' % (i, j), 'way["building"](BB);relation["building"](BB);', bb)

# elevation tiles (z13) for the new area
Z = 13
tx = lambda lon: int((lon + 180) / 360 * 2 ** Z)
ty = lambda lat: int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * 2 ** Z)
os.makedirs(os.path.join(RAW, 'dem'), exist_ok=True)
for x in range(tx(-122.54), tx(-122.17) + 1):
    for y in range(ty(37.885), ty(37.685) + 1):
        fn = os.path.join(RAW, 'dem', '%d_%d.png' % (x, y))
        if os.path.exists(fn):
            continue
        d = urllib.request.urlopen(urllib.request.Request('https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png' % (Z, x, y), headers=UA), timeout=60).read()
        open(fn, 'wb').write(d)
        print('dem', x, y)
print('done')
