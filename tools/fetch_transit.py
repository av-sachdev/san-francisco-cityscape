"""Downloads the raw OpenStreetMap data for BART (West Oakland to Balboa Park, with the
Transbay Tube), its station entrances, and the Caltrain stations at 4th & King and 22nd Street.
Writes tools/cache/transit_raw.json; tools/build_transit.py turns that into data/transit.json.
Data (c) OpenStreetMap contributors, ODbL."""
import json, os, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
S, W, N, E = 37.700, -122.475, 37.835, -122.265
B = f'{S},{W},{N},{E}'
Q = f"""[out:json][timeout:180];
(
  way["railway"~"^(subway|rail|light_rail)$"]["operator"~"BART|Bay Area Rapid Transit"]({B});
  way["railway"="subway"]({B});
  way["railway"~"^(subway|rail)$"]["name"~"BART|Transbay",i]({B});
  node["railway"="subway_entrance"]({B});
  node["railway"~"^(station|stop)$"]({B});
  node["public_transport"="station"]({B});
  way["railway"="station"]({B});
  way["public_transport"="station"]({B});
  way["building"="train_station"]({B});
  way["railway"="platform"]({B});
  way["public_transport"="platform"]["train"="yes"]({B});
  way["public_transport"="platform"]["subway"="yes"]({B});
);
out geom tags;"""

def main():
    os.makedirs(os.path.join(HERE, 'cache'), exist_ok=True)
    raw = None
    for url in ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
                'https://overpass.private.coffee/api/interpreter']:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(),
                                         headers={'User-Agent': 'sf-explorer-map-builder/1.0'})
            raw = urllib.request.urlopen(req, timeout=240).read()
            break
        except Exception as e:
            print(url, 'failed:', e)
    if raw is None:
        raise SystemExit('every Overpass server failed; try again later')
    out = os.path.join(HERE, 'cache', 'transit_raw.json')
    open(out, 'wb').write(raw)
    print('wrote', out, len(json.loads(raw)['elements']), 'elements')

if __name__ == '__main__':
    main()
