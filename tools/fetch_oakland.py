"""Downloads OpenStreetMap buildings, streets and trees for West Oakland around the BART station,
the part of the map added when the border grew east to take in West Oakland station.
Writes tools/cache/oakland_raw.json; tools/build_transit.py adds it to data/transit.json.
Data (c) OpenStreetMap contributors, ODbL."""
import json, os, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
S, W, N, E = 37.7990, -122.3250, 37.8170, -122.2860
B = f'{S},{W},{N},{E}'
Q = f"""[out:json][timeout:180];
(
  way["building"]({B});
  way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|pedestrian|motorway_link|trunk_link|primary_link|secondary_link)$"]({B});
  node["natural"="tree"]({B});
  way["leisure"~"^(park|playground)$"]({B});
);
out geom tags;"""

def main():
    os.makedirs(os.path.join(HERE, 'cache'), exist_ok=True)
    raw = None
    import time
    urls = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
            'https://overpass.private.coffee/api/interpreter']
    for attempt in range(4):
      if raw is not None:
        break
      if attempt:
        time.sleep(30)
      for url in urls:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(),
                                         headers={'User-Agent': 'sf-explorer-map-builder/1.0'})
            raw = urllib.request.urlopen(req, timeout=240).read()
            json.loads(raw)
            break
        except Exception as e:
            raw = None
            print(url, 'failed:', e)
    if raw is None:
        raise SystemExit('every Overpass server failed; try again later')
    out = os.path.join(HERE, 'cache', 'oakland_raw.json')
    open(out, 'wb').write(raw)
    print('wrote', out, len(json.loads(raw)['elements']), 'elements')

if __name__ == '__main__':
    main()
