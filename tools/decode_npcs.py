"""Extract NPC spawns from live Free Realms packet captures.

Deframes the SOE/UdpLibrary gateway stream (see soe_decode.py), unwraps the
gateway op-5 tunnel carriers, and decodes world packet op35 (BasePlayerUpdate)
sub-opcode 2 = AddNpc.

AddNpc payload layout (after [u16 op=35][u16 sub=2]), confirmed against capture:
  Guid          u64
  NameId        i32   (string-table id)
  ModelId       i32
  Unknown       u8
  ChatBubbleFg  i32
  ChatBubbleBg  i32
  ChatBubbleSz  i32
  Scale         f32
  Position      Vec4  (4x f32: X,Y,Z,W)
  Rotation      Quat  (4x f32: X,Y,Z,W)
  Animation     i32
  ... (attachments / collections follow; not needed for spawns)

Output: data/npc_spawns.{json,csv} in the repo, deduped by (capture, guid).
"""
import sys, os, struct, json, glob, collections, math

HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pcap_io import read_pcap
from soe_decode import Deframer

REPO=os.path.dirname(HERE)
CAP_DIR=os.path.join(REPO,'captures')
OUT_DIR=os.path.join(REPO,'data')

GATEWAY_OP_TUNNEL=5
WORLD_OP_PLAYERUPDATE=35
SUB_ADDNPC=2


def find_gateway_flows(path):
    """Return set of server-side flow keys (src,sp,dst,dp) carrying SOE traffic.

    A capture may hold several SOE sessions (login + multiple gateway ports), each
    on its own UDP 4-tuple. Each must be deframed independently or reliable-channel
    sequence numbers from different sessions corrupt one another. We treat any flow
    whose source emits SOE reliable/fragment/multi packets (byte0==0, type in the
    reliable family) as a server->client gateway flow.
    """
    soe=collections.Counter()
    for ts, src, sp, dst, dp, pl in read_pcap(path):
        if len(pl)>=2 and pl[0]==0 and pl[1] in (3,9,10,11,12,13,14,15,16):
            soe[(src,sp,dst,dp)]+=1
    # keep flows with a meaningful amount of reliable traffic
    return {k for k,v in soe.items() if v>=5}


def decode_addnpc(payload):
    # payload includes the [u16 op][u16 sub] header
    o=4
    try:
        guid=struct.unpack_from('<Q', payload, o)[0]; o+=8
        name_id=struct.unpack_from('<i', payload, o)[0]; o+=4
        model_id=struct.unpack_from('<i', payload, o)[0]; o+=4
        o+=1  # Unknown u8
        o+=12 # 3x i32 chat bubble fields
        scale=struct.unpack_from('<f', payload, o)[0]; o+=4
        px,py,pz,pw=struct.unpack_from('<4f', payload, o); o+=16
        rx,ry,rz,rw=struct.unpack_from('<4f', payload, o); o+=16
        anim=struct.unpack_from('<i', payload, o)[0]; o+=4
    except struct.error:
        return None
    return dict(guid=guid, name_id=name_id, model_id=model_id, scale=round(scale,4),
                x=round(px,3), y=round(py,3), z=round(pz,3), w=round(pw,3),
                rx=round(rx,4), ry=round(ry,4), rz=round(rz,4), rw=round(rw,4),
                heading_deg=round(math.degrees(math.atan2(rx,rz)),2),
                animation=anim)


def extract_capture(path):
    flows=find_gateway_flows(path)
    if not flows:
        return [], None
    # one independent deframer per server->client flow
    deframers={k:Deframer() for k in flows}
    for ts, src, sp, dst, dp, pl in read_pcap(path):
        key=(src,sp,dst,dp)
        d=deframers.get(key)
        if d is not None:
            d.feed(pl)
    npcs=[]
    for d in deframers.values():
        for p in d.out:
            if len(p)<7: continue
            if struct.unpack_from('<H', p, 0)[0]!=GATEWAY_OP_TUNNEL: continue
            payload=p[7:]
            if len(payload)<4: continue
            if struct.unpack_from('<H', payload, 0)[0]!=WORLD_OP_PLAYERUPDATE: continue
            if struct.unpack_from('<H', payload, 2)[0]!=SUB_ADDNPC: continue
            npc=decode_addnpc(payload)
            if npc: npcs.append(npc)
    servers=','.join(sorted({k[0]+':'+str(k[1]) for k in flows}))
    return npcs, servers


def plausible(n):
    # FabledRealms-ish world bounds sanity; reject NaN/inf
    for k in ('x','y','z'):
        v=n[k]
        if v!=v or abs(v)>1e6: return False
    return abs(n['w']-1.0)<0.01


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    caps=sorted(glob.glob(os.path.join(CAP_DIR,'*.pcap'))+glob.glob(os.path.join(CAP_DIR,'*.pcapng')))
    all_rows=[]
    per_cap={}
    for path in caps:
        name=os.path.basename(path)
        try:
            npcs, server=extract_capture(path)
        except Exception as e:
            print('  %-44s ERROR %s'%(name, e)); continue
        good=[n for n in npcs if plausible(n)]
        # dedupe within capture by guid (first occurrence)
        seen={}
        for n in good:
            if n['guid'] not in seen:
                seen[n['guid']]=n
        per_cap[name]=len(seen)
        print('  %-40s addnpc=%-5d unique=%-5d  flows=%s'%(name, len(npcs), len(seen), server))
        for n in seen.values():
            r=dict(n); r['capture']=name; all_rows.append(r)

    # Global dedupe of physical spawns: same guid at the same position = same NPC
    # (the p1/p2/p12 captures overlap sessions; this collapses the duplicates while
    # keeping distinct spawns that merely share a zone-local guid in different zones).
    uniq={}
    for r in all_rows:
        key=(r['guid'], r['x'], r['y'], r['z'])
        u=uniq.get(key)
        if u is None:
            u=dict(r); u.pop('capture'); u['captures']=[r['capture']]
            uniq[key]=u
        elif r['capture'] not in u['captures']:
            u['captures'].append(r['capture'])
    unique_rows=sorted(uniq.values(), key=lambda r:(r['model_id'], r['name_id'], r['x']))

    with open(os.path.join(OUT_DIR,'npc_spawns.json'),'w') as f:
        json.dump(all_rows, f, indent=1)
    with open(os.path.join(OUT_DIR,'npc_spawns_unique.json'),'w') as f:
        json.dump(unique_rows, f, indent=1)
    cols=['guid','name_id','model_id','scale','x','y','z','heading_deg',
          'rx','ry','rz','rw','animation']
    with open(os.path.join(OUT_DIR,'npc_spawns_unique.csv'),'w') as f:
        f.write(','.join(cols+['captures'])+'\n')
        for r in unique_rows:
            f.write(','.join(str(r[c]) for c in cols)+','+';'.join(r['captures'])+'\n')

    print('\nraw per-capture rows : %d'%len(all_rows))
    print('unique spawns        : %d  (deduped by guid+position)'%len(unique_rows))
    print('distinct guids       : %d'%len({r['guid'] for r in unique_rows}))
    print('distinct model_ids   : %d'%len({r['model_id'] for r in unique_rows}))
    print('distinct name_ids    : %d'%len({r['name_id'] for r in unique_rows}))
    print('\nWrote:')
    print('  data/npc_spawns.json         (raw per-capture rows)')
    print('  data/npc_spawns_unique.json  (deduped spawns + source captures)')
    print('  data/npc_spawns_unique.csv')


if __name__=='__main__':
    main()
