"""Free Realms SOE/UdpLibrary deframer (zero deps).

Reconstructs the ordered application (gateway) packet stream from one direction
of a captured UDP flow. Mirrors Sanctuary.UdpLibrary/UdpConnection.cs +
UdpReliableChannel.cs.

Key Free Realms specifics (confirmed from capture packets_1_just_gameserver.pcapng):
  * CrcBytes = 2  (trailing, stripped; not validated here)
  * EncryptMethod[0] = UserSupplied  -> this is zlib SOFT COMPRESSION, not a cipher:
        region after the preserved header byte(s) is [flag u8][payload];
        flag==1 -> payload is zlib-compressed; flag==0 -> raw.
  * EncryptMethod[1] = None
  * 4 reliable channels; Reliable1..4 = type 9..12, Fragment1..4 = 13..16.
"""
import struct, zlib

# UdpPacketType
ZERO_ESCAPE=0; CONNECT=1; CONFIRM=2; MULTI=3; BIG=4; TERMINATE=5; KEEPALIVE=6
CLOCKSYNC=7; CLOCKREFLECT=8; RELIABLE1=9; FRAGMENT1=13; GROUP=25; ORDERED=26
ORDERED2=27; UNREACHABLE=29
NONENCRYPT={CONNECT, CONFIRM, UNREACHABLE, 30}  # processed without crc/decompress
WRAP=30000


def _varint(buf, ptr):
    if buf[ptr]==0xff:
        if buf[ptr+1]==0xff and buf[ptr+2]==0xff:
            v=buf[ptr+3]<<24|buf[ptr+4]<<16|buf[ptr+5]<<8|buf[ptr+6]; return v, ptr+7
        v=buf[ptr+1]<<8|buf[ptr+2]; return v, ptr+3
    return buf[ptr], ptr+1


class ReliableChannel:
    def __init__(self):
        self.expected=None   # lazily set from first packet (handles mid-session captures)
        self.buf={}          # id -> (mode, payload)  mode: 'r' or 'f'
        self.big=None        # bytearray under construction
        self.big_target=0

    def _id(self, stamp):
        if self.expected is None:
            return stamp
        rid=(stamp | (self.expected & ~0xffff))
        if rid < self.expected-WRAP: rid+=0x10000
        if rid > self.expected+WRAP: rid-=0x10000
        return rid


class Deframer:
    def __init__(self, crc_bytes=2):
        self.crc_bytes=crc_bytes
        self.channels=[ReliableChannel() for _ in range(4)]
        self.out=[]          # ordered list of app (gateway) packets (bytes)

    # ---- public ----
    def feed(self, datagram):
        pl=datagram
        if len(pl)<2:
            return
        if pl[0]==0 and pl[1] in NONENCRYPT:
            self._cooked(pl); return
        if len(pl)<=self.crc_bytes:
            return
        region=pl[:len(pl)-self.crc_bytes]
        # decompress (UserSupplied soft-compression)
        if region[0]==0:
            preserved=region[:2]; comp=region[2:]
        else:
            preserved=region[:1]; comp=region[1:]
        if not comp:
            return
        flag=comp[0]; rest=comp[1:]
        if flag==1:
            try:
                body=zlib.decompress(rest)
            except Exception:
                return
        elif flag==0:
            body=rest
        else:
            return
        self._cooked(bytes(preserved)+body)

    # ---- internal ----
    def _cooked(self, data):
        if len(data)==0:
            return
        if data[0]!=0 or len(data)<=1:
            self.out.append(bytes(data)); return
        t=data[1]
        if t==ZERO_ESCAPE:
            self.out.append(bytes(data[1:]))
        elif t==MULTI:
            ptr=2; n=len(data)
            while ptr<n:
                ln=data[ptr]; ptr+=1
                if ptr+ln>n: break
                self._cooked(data[ptr:ptr+ln]); ptr+=ln
        elif t==GROUP:
            ptr=2; n=len(data)
            while ptr<n:
                ln,ptr=_varint(data,ptr)
                if ptr+ln>n: break
                self._cooked(data[ptr:ptr+ln]); ptr+=ln
        elif t in (ORDERED, ORDERED2):
            self.out.append(bytes(data[4:]))
        elif 9<=t<=12:
            self._reliable((t-9)%4, 'r', data)
        elif 13<=t<=16:
            self._reliable((t-13)%4, 'f', data)
        # else: acks / clocksync / keepalive / terminate -> ignore

    def _reliable(self, chan, mode, data):
        c=self.channels[chan]
        if len(data)<=4:
            return
        stamp=struct.unpack_from('>H', data, 2)[0]
        payload=data[4:]
        rid=c._id(stamp)
        if c.expected is None:
            c.expected=rid   # mid-session: start delivery from first packet seen
        if rid<c.expected:
            return  # duplicate
        if rid==c.expected:
            self._process(c, mode, payload)
            c.expected+=1
            while c.expected in c.buf:
                m,p=c.buf.pop(c.expected)
                self._process(c, m, p)
                c.expected+=1
        else:
            c.buf[rid]=(mode, bytes(payload))

    def _process(self, c, mode, payload):
        if mode=='r':
            if c.big is not None:
                return  # corrupt: reliable amid fragment
            self._cooked(payload)
        else:  # fragment
            if c.big is None:
                if len(payload)<4:
                    return
                c.big_target=struct.unpack_from('>I', payload, 0)[0]
                c.big=bytearray()
                payload=payload[4:]
            c.big+=payload
            if len(c.big)>=c.big_target:
                full=bytes(c.big[:c.big_target])
                c.big=None; c.big_target=0
                self._cooked(full)


def deframe_flow(path, src_filter=None, crc_bytes=2):
    """Return ordered list of app (gateway) packets from datagrams matching src_filter (ip)."""
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pcap_io import read_pcap
    d=Deframer(crc_bytes=crc_bytes)
    for ts, src, sp, dst, dp, pl in read_pcap(path):
        if src_filter and src!=src_filter:
            continue
        d.feed(pl)
    return d.out


if __name__=='__main__':
    import sys, collections
    path=sys.argv[1]; src=sys.argv[2] if len(sys.argv)>2 else None
    pkts=deframe_flow(path, src)
    print('app packets:', len(pkts))
    op=collections.Counter()
    for p in pkts:
        if len(p)>=2:
            op[struct.unpack_from('<H', p, 0)[0]]+=1
    print('gateway opcode histogram:')
    for k,v in op.most_common(20):
        print('  op %3d (0x%02x): %d'%(k,k,v))
