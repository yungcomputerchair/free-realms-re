# free-realms-re

AI-assisted Reverse-engineering notes for **FreeRealms**, an EOL MMO, with the goal of building a
full-featured community server so the game can be played again. This repo collects the protocol
findings recovered from `FreeRealms.exe` using [Ghidra](https://ghidra-sre.org/).

## Contents

| File | What it is |
| --- | --- |
| [`catalog.db`](./catalog.db) | **Source of truth.** SQLite database holding the raw catalog: `packets`, `base_families`, `c2s_ctors`, `rtti_hunt`. `PACKETS.md` and the dashboard are generated from this. |
| [`PACKETS.md`](./PACKETS.md) | The packet-system findings: wire model, the two `Base*Packet` architectures, direction convention, RTTI-walk method, and the full roster of **348 packets across 63 families**. _Generated from `catalog.db`._ |
| [`packet_dashboard.html`](./packet_dashboard.html) | Self-contained interactive dashboard (no server/network needed). Open it in any browser to search/filter every packet, browse the 0–255 opcode map, and explore family inheritance. _Generated from `catalog.db`._ |
| `build_packet_doc.py` / `build_dashboard.py` | Generators that read `catalog.db` and (re)write `PACKETS.md` and `packet_dashboard.html`. |
| [`NPC_CAPTURES.md`](./NPC_CAPTURES.md) | How we recovered **~3,500 NPC spawns** from authentic live packet captures (NPC placement exists nowhere in the client). Covers the SOE deframer, the `UserSupplied`=zlib finding, and the `AddNpc` layout. |
| `captures/` | Authentic live Free Realms UDP captures (pcap/pcapng) against the real `64.37.170.6` servers — the raw source for NPC extraction. |
| `tools/pcap_io.py`, `tools/soe_decode.py`, `tools/decode_npcs.py` | Zero-dependency pcap reader, SOE/UdpLibrary deframer, and `AddNpc` extractor. |
| `tools/label_areas.py`, `tools/render_map.py` | Label spawns by FabledRealms area/region (via `FabledRealmsAreas.xml`) and render the SVG spawn map. |
| `data/npc_spawns_unique.{json,csv}` | Deduped NPC spawn table (guid, name/model id, position, heading) + raw per-capture `npc_spawns.json`. |
| `data/npc_spawns_labeled.{json,csv}`, `data/npc_map.svg` | Region/area-labelled spawns and the rendered spawn map. |

## Regenerating the docs

`catalog.db` is the canonical data; the dashboard is derived. After editing the
database, regenerate it:

```bash
python build_dashboard.py      # -> packet_dashboard.html
```

## The packet system in one minute

- Packets are C++ objects rooted at `BasePacket`, addressed by an **`(opcode, sub_opcode)` tuple** — a single opcode often multiplexes a whole feature via its sub-opcode.
- Families come in two shapes: **derived-class-per-sub-opcode** (every message has its own RTTI name) and **single-class + runtime sub-opcode** (only the family opcode is recoverable). See `PACKETS.md` §2.
- Within derived families, a `Client`-prefixed class is **c2s**; the same name without the prefix is **s2c**. Nine opcodes are genuinely bidirectional channels.
- Login packets are wrapped in **application-layer RC4**. No cipher is used at the transport layer.

## Ground rule

Every name in this catalog is **code-derived** — taken from RTTI vftable class names or
log/format strings in the binary. Where the binary exposes only an opcode with no
recoverable name, the entry stays an `OpNN` / `subN_unnamed` placeholder rather than an
invented name.

## Status

The packet-mapping phase is **complete**: all 63 `Base*Packet` families resolved, 0
unmapped. See `PACKETS.md` for the full breakdown.
