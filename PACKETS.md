# FreeRealms Packet System — Reverse-Engineering Findings

This document captures what we recovered about the FreeRealms network protocol by reverse-engineering `FreeRealms.exe` in Ghidra. It is the companion reference to the interactive `packet_dashboard.html`.

**Ground rule for this catalog:** every name here is *code-derived* — taken from RTTI vftable class names or log/format strings in the binary. Where the binary exposes only an opcode with no recoverable name, the entry is left as an `OpNN` / `subN_unnamed` placeholder rather than an invented name.

## Contents

- 1. Wire model & object layout
- 2. The two `Base*Packet` architectures
- 3. Direction convention
- 4. RTTI-walk recovery method
- 5. Catalog summary
- 6. Mixed-direction (bidirectional) opcodes
- 7. Categories
- 8. Full family roster
- 9. Implications for the Rust server
- 10. Regenerating this document

## 1. Wire model & object layout

FreeRealms packets are C++ objects with a `BasePacket` root. The on-the-wire / in-memory layout of a packet object is:

| Offset | Field | Notes |
| --- | --- | --- |
| +0x00 | vftable pointer | `BasePacket` vftable, then overwritten by the most-derived class vftable in its ctor |
| +0x04 | `opcode` (i16 at word[1]) | the primary message id, 0–255 in practice |
| +0x08 | `sub_opcode` (word[2]) | selects the message *within* a family channel |
| +0x0c | derived fields | payload begins here |

A packet is therefore addressed by the **`(opcode, sub_opcode)` tuple**, not opcode alone. Many features multiplex dozens of distinct messages under a single opcode via the sub-opcode.

> **Crypto note (out of band):** FreeRealms applies whole-buffer RC4 at the *application* layer (both login and game packets), not SOE/UdpLibrary transport encryption. The login channel uses raw whole-payload RC4 with no leading crypto-flag padding.

## 2. The two `Base*Packet` architectures

Families split into two structural patterns — this distinction drives how much we could recover and how you should model them:

**(a) Derived-class-per-sub-opcode.** Each sub-opcode is its own C++ subclass with its own RTTI name, so we recovered a real name per message. Examples: `BaseChatPacket`, `BaseCombatPacket`, `BaseInventoryPacket`, `BaseHousingPacket`, `BaseClientUpdatePacket`, `BasePlayerUpdatePacket`.

**(b) Single class + runtime sub-opcode.** One C++ class for the whole family; the sub-opcode is just a value passed to the constructor at runtime, so there are **no per-sub-opcode RTTI names** to recover — only the family opcode and a `_ctor_subop` variant. Examples: `BaseFishingPacket` (op138), `BaseAbilityPacket` (op36), `BaseFactoryPacket` (op188), `BaseObjectivePacket` (op45), `BaseUiPacket` (op47), and all the minigame/vehicle families. For these, the vftable xref list is entirely destructors plus the single sub-op ctor — there are no subclasses to find.

## 3. Direction convention

Within derived-class families, the client-bound vs server-bound split is encoded in the class name prefix:

- A derived class prefixed **`Client`** (e.g. `ClientHousingPacket*`) is **c2s** (client → server).
- The same family **without** the `Client` prefix (e.g. `HousingPacket*`) is **s2c** (server → client).

This is how, for example, the 41 Housing sub-packets cleanly split into 23 c2s requests and 18 s2c broadcasts/replies.

## 4. RTTI-walk recovery method

The repeatable technique used to go from a class name to its base ctor / opcode:

1. `list_strings` filtered on `<ClassName>@` → the RTTI type-name string address.
2. `TypeDescriptor = string - 8`; xrefs to the TD → the `CompleteObjectLocator` (COL) TD-ptr field.
3. `COL = field - 0xC`; xrefs to the COL → the vftable's `[-1]` slot.
4. `vftable = slot + 4`; xrefs to the vftable → the constructors / destructors.
5. The base ctor sets `*this = BasePacket::vftable; this[1] = OPCODE; *this = Base<X>::vftable;` — the lowest-address small ctor is usually the base. A single xref result means a single-class (type-b) family.

Destructors are discriminated out: scalar-deleting dtors set the vftables in reverse order (`Base<X>` then `BasePacket`) and contain `if ((flags & 1) != 0) _free(this)`.

## 5. Catalog summary

**By direction:**

| Direction | Count |
| --- | --- |
| s2c | 190 |
| c2s | 134 |
| both | 24 |

**By recovery status** (how firmly each packet is pinned down):

| Status | Count | Meaning |
| --- | --- | --- |
| subop_verified | 201 | sub-opcode confirmed against the dispatcher |
| subop_unnamed | 32 | sub-opcode confirmed; no RTTI name (placeholder) |
| fields_verified | 31 | field layout decoded from the deserializer |
| virtual_dispatch | 18 | reached via a vtable slot; behavior speculative (OpNN_ name) |
| opcode_only | 18 | opcode known; single-class family, runtime sub-op |
| verified | 13 | fully verified opcode + fields |
| dispatch_mapped | 11 | mapped to a subsystem dispatch handler |
| subop_inline | 7 | sub-op handled inline (no separate class) |
| inline_handler | 6 | handler is inlined into the dispatcher |
| virtual_dispatch_noop | 5 | vtable slot present but handler is a no-op |
| base_found | 3 | base opcode + fields known |
| opcode_verified | 2 | opcode confirmed |
| semantic | 1 | identified by semantic/string evidence |

## 6. Mixed-direction (bidirectional) opcodes

Nine opcodes act as **two-way subsystem channels**: requests and results/broadcasts share the same opcode and are distinguished by sub-opcode. Direction is a property of the *sub-op*, not the opcode. Combat is the clearest action→fan-out example (you send one attack; the server replies with damage/miss/dodge/processed/boss-display).

| Opcode | Family | c2s subs | s2c subs | total |
| --- | --- | --- | --- | --- |
| 127 | BaseHousingPacket | 23 | 19 | 42 |
| 26 | BaseCommandPacket | 40 | 1 | 41 |
| 41 | BaseEncounterPacket | 23 | 1 | 24 |
| 40 | BaseGroupPacket | 15 | 1 | 16 |
| 42 | BaseInventoryPacket | 14 | 1 | 15 |
| 32 | BaseCombatPacket | 2 | 6 | 8 |
| 15 | BaseChatPacket | 5 | 1 | 6 |
| 205 | BaseSocialSharePacket | 2 | 3 | 5 |
| 156 | BaseFotomatPacket | 4 | 1 | 5 |

## 7. Categories

| Category | Total | c2s | s2c | both |
| --- | --- | --- | --- | --- |
| housing | 41 | 23 | 18 | 0 |
| command | 40 | 40 | 0 | 0 |
| ingamepurchase | 28 | 0 | 28 | 0 |
| encounter | 23 | 23 | 0 | 0 |
| group | 15 | 15 | 0 | 0 |
| base | 15 | 0 | 15 | 0 |
| inventory | 14 | 14 | 0 | 0 |
| minigame | 8 | 0 | 0 | 8 |
| combat | 7 | 2 | 5 | 0 |
| chat | 6 | 6 | 0 | 0 |
| repeatingactivity | 5 | 0 | 5 | 0 |
| Gateway | 5 | 0 | 5 | 0 |
| vehicle | 4 | 0 | 0 | 4 |
| socialshare | 4 | 2 | 2 | 0 |
| recipe | 4 | 0 | 4 | 0 |
| progressivequest | 4 | 0 | 4 | 0 |
| fotomat | 4 | 4 | 0 | 0 |
| playertitle | 3 | 0 | 3 | 0 |
| namechange | 3 | 0 | 3 | 0 |
| claim | 3 | 0 | 3 | 0 |
| activity | 3 | 0 | 0 | 3 |
| ui | 2 | 0 | 0 | 2 |
| report | 2 | 2 | 0 | 0 |
| promotional | 2 | 0 | 2 | 0 |
| namecheck | 2 | 1 | 1 | 0 |
| zone | 1 | 1 | 0 | 0 |
| system | 1 | 0 | 0 | 1 |
| social | 1 | 0 | 0 | 1 |
| session | 1 | 1 | 0 | 0 |
| objective | 1 | 0 | 0 | 1 |
| loyalty | 1 | 0 | 0 | 1 |
| fishing | 1 | 0 | 0 | 1 |
| factory | 1 | 0 | 0 | 1 |
| ability | 1 | 0 | 0 | 1 |
| PlayerUpdate | 1 | 0 | 1 | 0 |
| Ignore | 1 | 0 | 1 | 0 |
| Friend | 1 | 0 | 1 | 0 |
| ClientUpdate | 1 | 0 | 1 | 0 |
| AdventurersJournal | 1 | 0 | 1 | 0 |
| Ability | 1 | 0 | 1 | 0 |

## 8. Full family roster

All 63 `Base*Packet` families, ordered by opcode.

| Family | Opcode | Hex | Ctor | Status | Notes |
| --- | --- | --- | --- | --- | --- |
| BaseChatPacket | 15 | 0x0f | 0x00b0d9a0 | c2s_done | 5 subs: PacketChat, EnterArea, DebugChat, FromStringId, TellEcho |
| BaseCommandPacket | 26 | 0x1a | 0x008a2820 | c2s_done | 40 members |
| BaseCombatPacket | 32 | 0x20 | 0x00a29780 | c2s_done | 7 subs (Combat req+result) |
| BaseVehicleRacePacket | 33 | 0x21 | 0x00b992d0 | opcode_only |  |
| BaseVehicleDemolitionDerbyPacket | 34 | 0x22 | 0x009e9f20 | opcode_only |  |
| BasePlayerUpdatePacket | 35 | 0x23 |  | s2c_done | op35 PlayerUpdate subpackets enumerated in s2c phase |
| BaseAbilityPacket | 36 | 0x24 | 0x00a2cb10 | opcode_only | single class op36, runtime subop; ctor_subop 0x00a2cb70 |
| BaseClientUpdatePacket | 38 | 0x26 |  | s2c_done | op38 ClientUpdate subpackets enumerated in s2c phase |
| BaseMiniGameBossPacket | 39 | 0x27 | 0x00c47db0 | subop_verified |  |
| BaseMiniGamePacket | 39 | 0x27 | 0x008a4420 | base_found |  |
| BaseGroupPacket | 40 | 0x28 | 0x008a35c0 | c2s_done | 15 members |
| BaseEncounterPacket | 41 | 0x29 | 0x008a2fd0 | c2s_done | 23 members |
| BaseInventoryPacket | 42 | 0x2a | 0x00a10400 | c2s_done | 14 members (equip/use/style/storage) |
| BaseObjectivePacket | 45 | 0x2d | 0x009aa4c0 | opcode_only | single class op45, runtime subop |
| BaseTaskPacket | 47 | 0x2f | 0x00a86710 | opcode_only | extends BaseUiPacket op47; field@+0xc |
| BaseUiPacket | 47 | 0x2f | 0x00a86640 | opcode_only | base op47; Task derives |
| BaseQuestPacket | 49 | 0x31 |  | s2c_done |  |
| BaseTradePacket | 59 | 0x3b |  | s2c_inline |  |
| BaseRecipePacket | 63 | 0x3f | 0x00c8a2b0 | s2c_done | 4 subtypes |
| BaseInGamePurchasePacket | 66 | 0x42 |  | s2c_done | 28 subtypes (names deferred; deser FUN addrs recorded) |
| BaseQuickChatPacket | 67 | 0x43 |  | s2c_done |  |
| BaseReportPacket | 68 | 0x44 | 0x008a5650 | c2s_done | 2 members |
| BaseAcquaintancePacket | 72 | 0x48 |  | s2c_done | 3 subs |
| BaseFriendPacket | 74 | 0x4a |  | s2c_done |  |
| BaseSoccerPacket | 76 | 0x4c | 0x00b73040 | opcode_only |  |
| BaseBroadcastPacket | 77 | 0x4d |  | s2c_done |  |
| BaseBugSubmissionPacket | 83 | 0x53 | 0x009f8800 | opcode_only |  |
| BaseShipCombatPacket | 94 | 0x5e |  | s2c_inline |  |
| BaseMiniGameAdminPacket | 95 | 0x5f | 0x009a97c0 | base_found |  |
| BaseLobbyPacket | 101 | 0x65 | 0x008a3ce0 | opcode_only |  |
| BaseLobbyGameDefinitionPacket | 102 | 0x66 | 0x008a4970 | opcode_only |  |
| BaseFirstTimeEventPacket | 107 | 0x6b |  | s2c_done |  |
| BaseClaimPacket | 108 | 0x6c | 0x009ff290 | s2c_done | 3 subs (1 unnamed) |
| BaseIgnorePacket | 112 | 0x70 |  | s2c_done |  |
| BasePromotionalPacket | 114 | 0x72 | 0x00a057e0 | s2c_done | 2 subs |
| BaseHousingPacket | 127 | 0x7f | 0x00aa4930 | c2s_done | 41 members (Client*=c2s, Housing*=s2c) |
| BaseGuildPacket | 129 | 0x81 |  | s2c_done | 9 ctors |
| BaseBrokerPacket | 130 | 0x82 |  | s2c_done |  |
| BaseBattleMagesPacket | 133 | 0x85 | 0x00b6f250 | opcode_only |  |
| BaseVehicleLoadoutPacket | 137 | 0x89 | 0x008a4c40 | opcode_only |  |
| BaseFishingPacket | 138 | 0x8a | 0x00b608b0 | opcode_only | single class op138, runtime subop (no derived subtypes); ctor_subop 0x00b60910 |
| BaseVehiclePartPacket | 139 | 0x8b | 0x009d2310 | opcode_only |  |
| BaseCancelMatchRequestPacket | 141 | 0x8d |  | resolved | CancelMatchRequestPacket@EncounterMatchmaking; member of Matchmaking op141 |
| BaseMatchmakingPacket | 141 | 0x8d | 0x00a7f0d0 | opcode_only |  |
| BaseRepeatingActivityPacket | 143 | 0x8f | 0x00ad9620 | s2c_done | 5 subs |
| BaseInspectPacket | 149 | 0x95 |  | s2c_done |  |
| BaseAchievementPacket | 150 | 0x96 |  | s2c_done | 7 subs |
| BasePlayerTitlePacket | 152 | 0x98 | 0x00b491a0 | s2c_done | 3 subs |
| BaseFotomatPacket | 156 | 0x9c | 0x008a23f0 | c2s_done | 4 members (NEW this pass) |
| BaseCoinStorePacket | 165 | 0xa5 |  | s2c_done |  |
| BaseActivityPacket | 167 | 0xa7 | 0x008a21f0 | subop_verified |  |
| BaseActivityServicePacket | 167 | 0xa7 |  | s2c_inline |  |
| BaseScheduledActivityPacket | 167 | 0xa7 | 0x00bdee00 | subop_verified |  |
| BaseLoyaltyRewardPacket | 173 | 0xad | 0x008a5190 | opcode_only |  |
| BaseRatingPacket | 174 | 0xae |  | s2c_done |  |
| BaseFactoryPacket | 188 | 0xbc | 0x009d9070 | opcode_only | single class op188, runtime subop; ctor_subop 0x009d90d0 |
| BaseNameChangePacket | 192 | 0xc0 | 0x00a0ff60 | s2c_done | 3 subs |
| AnnouncementBasePacket | 193 | 0xc1 | 0x00a3df30 | s2c_done |  |
| BaseSnsIntegrationPacket | 197 | 0xc5 | 0x00bb5640 | opcode_only |  |
| BaseSocialSharePacket | 205 | 0xcd | 0x00ade960 | c2s_done | 4 members (NEW this pass) |
| BaseProgressiveQuestPacket | 207 | 0xcf | 0x00bdc8a0 | s2c_done | 4 subs (unnamed) |
| BaseAdventurersJournalPacket | 209 | 0xd1 |  | s2c_done |  |
| BaseCheckNamePacket |  |  |  | resolved | not a Base family; RTTI=CheckNamePacket@NameChange (member of NameChange op192) + standalone PacketCheckNameRequest op210/Reply op211 |

## 9. Implications on server design

- **Dispatch on the `(opcode, sub_opcode)` tuple.** A single opcode often multiplexes a whole feature; the sub-opcode picks the message.

- **Keep packet structs decoupled from opcodes.** A family like op127 (Housing) can be one enum holding both inbound and outbound variants; the router decides handling by sub-op. Don't bake the opcode into the struct.

- **Treat direction as message metadata,** not an opcode-level property — the same opcode carries both c2s and s2c sub-ops (see §6).

- **Type-(b) families** (single-class/runtime-subop) won't give you per-message names; model them as `Family { sub_opcode, payload }` and decode by sub-op value.

- **Application-layer RC4** wraps every login packet; decrypt/encrypt the whole buffer before/after (de)serialization.
