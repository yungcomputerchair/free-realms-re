"""Label NPC spawns with FabledRealms areas/regions by position.

FreeRealms' overworld is the single seamless zone "FabledRealms" (confirmed via the
op43 ZoneDetails packet in the session-start captures). The human-recognisable
sub-locations (Sanctuary, Snowhill, Briarwood, Seaside, Blackspore, ...) are *areas*
defined spatially in the client's custom/FabledRealmsAreas.xml. We label each spawn by
the area volume that contains it, and derive a macro "region" from the area-name prefix.

Reads  : data/npc_spawns_unique.json, data/FabledRealmsAreas.xml
Writes : data/npc_spawns_labeled.{json,csv}
"""
import os, re, json, math, collections

HERE=os.path.dirname(os.path.abspath(__file__))
REPO=os.path.dirname(HERE)
DATA=os.path.join(REPO,'data')

# spelling variants -> canonical macro region
ALIAS={'thewilds':'thewild', 'merryvale':'meryvale'}


def load_areas(path):
    data=open(path, encoding='utf-8', errors='replace').read()
    areas=[]
    for d in re.findall(r'<AreaDefinition ([^>]*?)/?>', data):
        a=dict(re.findall(r'(\w+)="([^"]*)"', d))
        name=a.get('name','?')
        region=re.split(r'[ _]', name)[0].lower().rstrip('0123456789')
        region=ALIAS.get(region, region)
        try:
            x1=float(a['x1']); y1=float(a['y1']); z1=float(a['z1'])
        except (KeyError, ValueError):
            continue
        if a.get('shape')=='box' and 'x2' in a:
            x2=float(a['x2']); y2=float(a['y2']); z2=float(a['z2'])
            vol=abs((x2-x1)*(z2-z1)) or 1.0
            areas.append(('box', name, region,
                          (min(x1,x2),min(y1,y2),min(z1,z2),max(x1,x2),max(y1,y2),max(z1,z2)), vol))
        else:
            r=float(a.get('radius',0) or 0)
            if r<=0: continue
            areas.append(('sphere', name, region, (x1,y1,z1,r), math.pi*r*r))
    return areas


def contains(area, x, y, z):
    kind, name, region, g, vol = area
    if kind=='sphere':
        cx,cy,cz,r=g
        return (x-cx)**2+(y-cy)**2+(z-cz)**2 <= r*r
    x1,y1,z1,x2,y2,z2=g
    return x1<=x<=x2 and y1<=y<=y2 and z1<=z<=z2


def nearest_region(areas, x, y, z):
    best=None; bd=1e30
    for kind, name, region, g, vol in areas:
        if kind=='sphere':
            cx,cy,cz,r=g
        else:
            cx=(g[0]+g[3])/2; cy=(g[1]+g[4])/2; cz=(g[2]+g[5])/2
        d=(x-cx)**2+(y-cy)**2+(z-cz)**2
        if d<bd: bd=d; best=region
    return best, math.sqrt(bd)


def main():
    rows=json.load(open(os.path.join(DATA,'npc_spawns_unique.json')))
    areas=load_areas(os.path.join(DATA,'FabledRealmsAreas.xml'))
    print('areas loaded:', len(areas))

    # popularity of each region prefix = how many area volumes define it.
    # Real places (snowhill, sanctuary, thewild...) have many; ambiance/effect
    # bubbles (amb, fireflies, daresconcert...) have few. Used to prefer the
    # enclosing macro-region over an incidental effect sphere.
    pop=collections.Counter(a[2] for a in areas)

    for r in rows:
        x,y,z=r['x'],r['y'],r['z']
        hits=[a for a in areas if contains(a, x, y, z)]
        if hits:
            # prefer the most "place-like" region; break ties by smaller volume
            hits.sort(key=lambda a:(-pop[a[2]], a[4]))
            r['region']=hits[0][2]
            # most specific (smallest) containing area keeps the precise label
            specific=min(hits, key=lambda a:a[4])
            r['area']=specific[1]
            r['area_exact']=True
        else:
            reg,dist=nearest_region(areas, x, y, z)
            r['area']=None
            r['region']=reg
            r['area_exact']=False

    # Some spots are only covered by ambiance volumes (no macro-region sphere),
    # e.g. the far-NE desert beyond Briarwood is only inside AMB_BED_Desert /
    # AMB_EMIT_River|Waterfall bubbles. Recover a sensible region name for them.
    for r in rows:
        if r['region']=='amb':
            m=re.match(r'AMB_BED_([A-Za-z]+)', r['area'] or '')
            r['region']=m.group(1).lower() if m else 'desert'

    with open(os.path.join(DATA,'npc_spawns_labeled.json'),'w') as f:
        json.dump(rows, f, indent=1)
    cols=['region','area','area_exact','guid','name_id','model_id','scale',
          'x','y','z','heading_deg','animation']
    with open(os.path.join(DATA,'npc_spawns_labeled.csv'),'w') as f:
        f.write(','.join(cols+['captures'])+'\n')
        for r in rows:
            f.write(','.join(str(r.get(c,'')) for c in cols)+','+';'.join(r['captures'])+'\n')

    # summary
    reg=collections.Counter(r['region'] for r in rows)
    exact=sum(1 for r in rows if r['area_exact'])
    print('exact area hits: %d / %d (%.0f%%)'%(exact,len(rows),100*exact/len(rows)))
    print('\n%-20s %6s  %s'%('region','spawns','distinct_models'))
    bymodel=collections.defaultdict(set)
    for r in rows: bymodel[r['region']].add(r['model_id'])
    for k,v in reg.most_common():
        print('  %-18s %6d  %d'%(k, v, len(bymodel[k])))
    print('\nWrote data/npc_spawns_labeled.{json,csv}')


if __name__=='__main__':
    main()
