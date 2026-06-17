"""Zero-dependency pcap + pcapng reader. Yields (ts, src_ip, sport, dst_ip, dport, udp_payload)."""
import struct, socket

def _ip_udp(linktype, frame):
    # strip link layer -> return (proto, src, dst, l4payload) for IPv4/UDP only
    if linktype == 1:            # Ethernet
        if len(frame) < 14: return None
        eth = struct.unpack('!H', frame[12:14])[0]
        off = 14
        if eth == 0x8100:        # VLAN
            eth = struct.unpack('!H', frame[16:18])[0]; off = 18
        if eth != 0x0800: return None
    elif linktype == 101:        # raw IP
        off = 0
    elif linktype in (113,):     # Linux SLL
        off = 16
    else:
        return None
    ip = frame[off:]
    if len(ip) < 20 or (ip[0] >> 4) != 4: return None
    ihl = (ip[0] & 0xf) * 4
    proto = ip[9]
    if proto != 17: return None  # UDP
    src = socket.inet_ntoa(ip[12:16]); dst = socket.inet_ntoa(ip[16:20])
    udp = ip[ihl:]
    if len(udp) < 8: return None
    sport, dport, ulen = struct.unpack('!HHH', udp[:6])
    return (src, sport, dst, dport, udp[8:])

def read_pcap(path):
    with open(path,'rb') as f:
        data = f.read()
    magic = data[:4]
    if magic in (b'\xd4\xc3\xb2\xa1', b'\xa1\xb2\xc3\xd4'):
        be = magic == b'\xa1\xb2\xc3\xd4'
        en = '>' if be else '<'
        linktype = struct.unpack(en+'I', data[20:24])[0]
        off = 24
        while off + 16 <= len(data):
            ts_sec, ts_usec, caplen, origlen = struct.unpack(en+'IIII', data[off:off+16])
            off += 16
            frame = data[off:off+caplen]; off += caplen
            r = _ip_udp(linktype, frame)
            if r: yield (ts_sec + ts_usec/1e6,) + r
    elif magic == b'\x0a\x0d\x0d\x0a':
        yield from _read_pcapng(data)
    else:
        raise ValueError('unknown magic %r' % magic)

def _read_pcapng(data):
    off = 0; en = '<'; linktypes = {}; ifidx = 0
    while off + 12 <= len(data):
        btype, blen = struct.unpack_from(en+'II', data, off)
        if btype == 0x0A0D0D0A:
            bom = data[off+8:off+12]
            en = '<' if bom == b'\x4d\x3c\x2b\x1a' else '>'
            btype, blen = struct.unpack_from(en+'II', data, off)
        body = data[off:off+blen]
        if btype == 0x00000001:  # Interface Description
            lt = struct.unpack_from(en+'H', body, 8)[0]
            linktypes[ifidx] = lt; ifidx += 1
        elif btype == 0x00000006:  # Enhanced Packet Block
            iface, th, tl, caplen, origlen = struct.unpack_from(en+'IIIII', body, 8)
            frame = body[28:28+caplen]
            lt = linktypes.get(iface, 1)
            r = _ip_udp(lt, frame)
            if r: yield (((th<<32)|tl)/1e6,) + r
        elif btype == 0x00000003:  # Simple Packet Block
            origlen = struct.unpack_from(en+'I', body, 8)[0]
            frame = body[12:12+origlen]
            r = _ip_udp(linktypes.get(0,1), frame)
            if r: yield (0.0,) + r
        if blen == 0: break
        off += blen

if __name__ == '__main__':
    import sys, collections
    flows = collections.Counter()
    n = 0
    for ts, src, sp, dst, dp, pl in read_pcap(sys.argv[1]):
        flows[(src,sp,dst,dp)] += 1; n += 1
    print('udp datagrams:', n)
    for k,v in flows.most_common(12):
        print(v, k)
