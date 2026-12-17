import json, sys, time, urllib.request, urllib.parse, os
RAW=sys.argv[1]
S,W,N,E=37.700,-122.535,37.860,-122.268
UA={'User-Agent':'sf3d-map-builder/1.0'}
def q(name,body,bbox=(S,W,N,E)):
    fn=os.path.join(RAW,name+'.json')
    if os.path.exists(fn) and os.path.getsize(fn)>100: print('have',name); return
    b='%f,%f,%f,%f'%bbox
    ql='[out:json][timeout:300];('+body.replace('BB',b)+');out body geom;'
    for attempt in range(4):
        try:
            req=urllib.request.Request('https://overpass-api.de/api/interpreter',data=urllib.parse.urlencode({'data':ql}).encode(),headers=UA)
            d=urllib.request.urlopen(req,timeout=400).read()
            json.loads(d); open(fn,'wb').write(d); print(name,len(d)); time.sleep(3); return
        except Exception as e:
            print('retry',name,e); time.sleep(20*(attempt+1))
    raise SystemExit('failed '+name)
q('coast','way["natural"="coastline"](BB);')
q('water','way["natural"="water"](BB);relation["natural"="water"](BB);way["landuse"="reservoir"](BB);way["water"](BB);')
q('piers','way["man_made"="pier"](BB);relation["man_made"="pier"](BB);way["man_made"="breakwater"](BB);way["man_made"="groyne"](BB);')
q('sand','way["natural"="beach"](BB);relation["natural"="beach"](BB);way["natural"="sand"](BB);')
q('green','way["leisure"~"park|golf_course|garden|nature_reserve|pitch|playground|dog_park"](BB);relation["leisure"~"park|golf_course|garden|nature_reserve"](BB);way["landuse"~"grass|recreation_ground|cemetery|forest|meadow|village_green"](BB);relation["landuse"~"cemetery|forest|grass|recreation_ground"](BB);way["natural"~"wood|scrub|grassland|heath"](BB);relation["natural"~"wood|scrub|grassland|heath"](BB);')
q('roads','way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|service|pedestrian)$"](BB);')
q('rail','way["railway"~"^(tram|light_rail|rail|cable_car)$"](BB);')
q('trees','node["natural"="tree"](BB);')
n=4
for i in range(n):
  for j in range(n):
    bb=(S+(N-S)*i/n,W+(E-W)*j/n,S+(N-S)*(i+1)/n,W+(E-W)*(j+1)/n)
    q('bld_%d_%d'%(i,j),'way["building"](BB);relation["building"](BB);',bb)
print('done')
