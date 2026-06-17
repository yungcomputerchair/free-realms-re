"""Render an SVG map of the recovered NPC spawns, coloured by FabledRealms region.

Zero-dependency (hand-written SVG).

Orientation: Free Realms' in-game compass is North = world +X, East = world +Z
(derived from the cardinal layout Snowhill=N/Briarwood=E/Seaside=S/Blackspore=W and
the area coordinates in FabledRealmsAreas.xml). So we plot:
    screen right = world +Z  (East)
    screen up    = world +X  (North)
NB: FR's macro-regions are not arranged on a clean orthogonal cross, so this is the
best-fit compass; Snowhill lands north and Briarwood east as expected.

Spawns whose model id is in the 3600-3700 "creature" family (the wild mob packs) are
drawn with a red outline to highlight likely combat grounds.

Reads  : data/npc_spawns_labeled.json
Writes : data/npc_map.svg
"""
import os, json, collections, html

HERE=os.path.dirname(os.path.abspath(__file__))
DATA=os.path.join(os.path.dirname(HERE),'data')

PALETTE=['#e6194B','#3cb44b','#4363d8','#f58231','#911eb4','#42d4f4','#f032e6',
         '#bfef45','#fabed4','#469990','#dcbeff','#9A6324','#800000','#808000',
         '#000075','#a9a9a9']

W=1200; PAD=70

# world -> compass: East = +Z, North = +X
def east(r):  return r['z']
def north(r): return r['x']

def main():
    rows=json.load(open(os.path.join(DATA,'npc_spawns_labeled.json')))
    es=[east(r) for r in rows]; ns=[north(r) for r in rows]
    mine,maxe=min(es),max(es); minn,maxn=min(ns),max(ns)
    spane=maxe-mine; spann=maxn-minn
    scale=(W-2*PAD)/spane
    H=int(spann*scale+2*PAD)

    def sx(e): return PAD+(e-mine)*scale
    def sy(n): return H-PAD-(n-minn)*scale   # north up

    counts=collections.Counter(r['region'] for r in rows)
    order=[r for r,_ in counts.most_common()]
    color={r:PALETTE[i%len(PALETTE)] for i,r in enumerate(order)}

    out=[]
    out.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
               'viewBox="0 0 %d %d" font-family="sans-serif">'%(W,H,W,H))
    out.append('<rect width="%d" height="%d" fill="#0f1117"/>'%(W,H))

    # grid every 500 world units
    out.append('<g stroke="#222831" stroke-width="1">')
    ge=int(mine//500)*500
    while ge<=maxe:
        out.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d"/>'%(sx(ge),PAD,sx(ge),H-PAD)); ge+=500
    gn=int(minn//500)*500
    while gn<=maxn:
        out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>'%(PAD,sy(gn),W-PAD,sy(gn))); gn+=500
    out.append('</g>')
    # axis labels (world coords behind the compass mapping)
    out.append('<g fill="#5a6473" font-size="11">')
    ge=int(mine//500)*500
    while ge<=maxe:
        out.append('<text x="%.1f" y="%d" text-anchor="middle">Z=%d</text>'%(sx(ge),H-PAD+16,ge)); ge+=500
    gn=int(minn//500)*500
    while gn<=maxn:
        out.append('<text x="%d" y="%.1f">X=%d</text>'%(6,sy(gn)+4,gn)); gn+=500
    out.append('</g>')

    # spawns
    out.append('<g>')
    for r in rows:
        c=color[r['region']]
        creature=3600<=r['model_id']<3700
        cx,cy=sx(east(r)),sy(north(r))
        if creature:
            out.append('<circle cx="%.1f" cy="%.1f" r="3.1" fill="%s" stroke="#ff2d2d" stroke-width="0.9"/>'%(cx,cy,c))
        else:
            out.append('<circle cx="%.1f" cy="%.1f" r="2.1" fill="%s" fill-opacity="0.85"/>'%(cx,cy,c))
    out.append('</g>')

    # title + compass (N up, E right)
    out.append('<text x="%d" y="28" fill="#e6e9ef" font-size="20" font-weight="bold">'
               'Free Realms &#8212; FabledRealms NPC spawns (%d, recovered from live captures)</text>'%(PAD,len(rows)))
    out.append('<text x="%d" y="46" fill="#8b93a3" font-size="12">'
               'compass: North = world +X (up), East = world +Z (right)</text>'%PAD)
    ax=W-PAD-6; ay=64
    out.append('<g stroke="#e6e9ef" stroke-width="2" fill="#e6e9ef">'
               '<line x1="%d" y1="%d" x2="%d" y2="%d"/>'
               '<line x1="%d" y1="%d" x2="%d" y2="%d"/>'
               '<polygon points="%d,%d %d,%d %d,%d"/></g>'%(
                   ax,ay+30,ax,ay, ax-22,ay+15,ax+14,ay+15,
                   ax,ay-4,ax-5,ay+7,ax+5,ay+7))
    out.append('<g fill="#e6e9ef" font-size="11" text-anchor="middle">'
               '<text x="%d" y="%d">N</text><text x="%d" y="%d">E</text></g>'%(ax,ay-7,ax+22,ay+19))

    # legend
    lx=PAD; ly=H-PAD+34
    out.append('<g font-size="12">')
    col=0; row=0
    for reg in order:
        x=lx+col*210; y=ly+row*18
        out.append('<circle cx="%d" cy="%d" r="5" fill="%s"/>'%(x,y-4,color[reg]))
        out.append('<text x="%d" y="%d" fill="#c7ccd6">%s (%d)</text>'%(x+10,y,html.escape(reg),counts[reg]))
        row+=1
        if ly+row*18>H-8: row=0; col+=1
    # combat legend marker
    x=lx+col*210; y=ly+row*18
    out.append('<circle cx="%d" cy="%d" r="5" fill="#888" stroke="#ff2d2d" stroke-width="1.4"/>'%(x,y-4))
    out.append('<text x="%d" y="%d" fill="#c7ccd6">creature/combat (model 3600-99)</text>'%(x+10,y))
    out.append('</g>')

    out.append('</svg>')
    path=os.path.join(DATA,'npc_map.svg')
    open(path,'w').write('\n'.join(out))
    print('wrote %s  (%dx%d, %d spawns, %d regions)'%(path,W,H,len(rows),len(order)))


if __name__=='__main__':
    main()
