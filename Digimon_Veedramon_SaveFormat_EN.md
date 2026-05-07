# Digimon: Anode Tamer & Cathode Tamer — Veedramon Version (HK Color)
## Save File Format & Modification Guide

Target ROM: `Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc` (4 MB, WonderSwan Color cartridge)

This document covers every empirically reproducible aspect of the save format: the SRAM map, save-block structure, CRC-16 protection, per-slot fields, the Digimon ID table, character encoding, modification workflow, and a self-contained Python toolkit. Anyone who can read/write binary files and run Python can use this guide to modify saves.

---

## Table of Contents

1. [Overview & What You Need](#1-overview--what-you-need)
2. [SRAM 32 KB Memory Map](#2-sram-32-kb-memory-map)
3. [Save Block Structure (CRC-Protected)](#3-save-block-structure-crc-protected)
4. [CRC-16 Algorithm](#4-crc-16-algorithm)
5. [Character Encoding (Name Fields)](#5-character-encoding-name-fields)
6. [Per-Slot Layout](#6-per-slot-layout)
7. [Digimon / Skill ID Table](#7-digimon--skill-id-table)
8. [Python Toolkit (Self-Contained)](#8-python-toolkit-self-contained)
9. [Common Modification Recipes](#9-common-modification-recipes)
10. [Modification Checklist](#10-modification-checklist)
11. [Partially Solved / Open Questions](#11-partially-solved--open-questions)
12. [Reverse Engineering History](#12-reverse-engineering-history)

---

## 1. Overview & What You Need

| You need | Notes |
|---|---|
| Original ROM (4 MB `.wsc`) | Source of the CRC-16 lookup table at ROM offsets `0x3D0637` / `0x3D0737`. Bring your own legal dump. |
| SRAM dump (`.sav`, **exactly 32768 bytes**) | The save itself. Dump it from your cartridge or emulator. |
| Python 3.8+ | To run the patching script. |
| Any WSC emulator | To verify the modified save loads. |

**Note:** the `.ieeprom` file (2 KB) holds the WonderSwan system EEPROM (player name / birthday / language) — unrelated to this game's save. Not covered here.

---

## 2. SRAM 32 KB Memory Map

The full 32 KB SRAM, divided into regions:

| Range | Purpose | CRC-protected? |
|---|---|---|
| `$0000-$09FF` | System / WSC BIOS / progress magic | No (fallback-tolerant) |
| `$0A00-$1FFF` | **Working memory** (live runtime state, including the slot table) | No (overwritten on load) |
| `$2000-$3FFF` | Working memory secondary copy (cache / DigiVice mirror, suspected) | No |
| `$4000` | **Sentinel byte, MUST = 0** | Global check |
| `$4001-$4FBF` | Global shared data (settings / bestiary / flags) | Partial |
| `$4FC2` | **Sentinel byte, MUST = 0** | Global check |
| `$4FC3-$5FFD` | Mid-section padding | No |
| **`$6000-$6B26`** | **Save Block 0 (CRC-protected)** | ✅ **CRC** |
| **`$6B29-$764D`** | **Save Block 1 (rotation backup, identical content)** | ✅ **CRC** |
| `$764E-$7FFE` | Mid-section padding | No |
| `$7FFF` | **Sentinel byte, MUST = 0** | Global check |

### The Three Sentinel Bytes

`$4000`, `$4FC2`, and `$7FFF` **must remain `0`**. If any is non-zero, the BIOS / cartridge refuses to load (you won't even see the save on the title screen). This is a global hard check.

### Why Two Save Blocks?

`$6000` and `$6B29` are dual backups (rotation backup) of the same save. Both blocks have **identical content**; the game picks whichever has a valid CRC and is newest. When modifying, **both blocks must be updated and have their CRCs recomputed in sync**, otherwise the game will load the older one or refuse to load.

Bank stride = `$6B29 - $6000 = $0B29` (2857 bytes).

> Working memory (`$0A00-$3FFF`) modifications have no effect — they're overwritten on load. CRC covers only save blocks, not working memory.

---

## 3. Save Block Structure (CRC-Protected)

Layout of each save block:

| Offset | Size | Content |
|---|---|---|
| `+0x000` | 1 | **Magic 1** = `$02` |
| `+0x001..+0x002` | 2 | length (LE16) — observed constant = `$0B1F` (2847) |
| `+0x003..+0x003+len-1` | length | data (serialized game state, slots live here) |
| `+0x003+len` | 1 | **Magic 2** = `$03` |
| `+0x004+len..+0x005+len` | 2 | **CRC-16 (BIG-ENDIAN)** |

Absolute positions of both blocks:

| Bank | base | data range | magic2 position | CRC position |
|---|---|---|---|---|
| Block 0 | `$6000` | `$6003-$6B21` | `$6B22` | `$6B23-$6B24` |
| Block 1 | `$6B29` | `$6B2C-$764A` | `$764B` | `$764C-$764D` |

**CRC coverage** = `length + 3 bytes` (from `+0x001` through `+0x003+len` inclusive of magic2; **not** including the CRC bytes themselves).

**CRC is stored BIG-ENDIAN** (unusual since the V30MZ CPU is little-endian).

---

## 4. CRC-16 Algorithm

### Specification

- Polynomial = **`0x8911`**
- Initial value (init) = **`0x0000`**
- Byte-at-a-time table-driven, **left-shift variant** (not the more common right-shift / reflected variant)
- Stored **big-endian**

### Recurrence

```
CRC = (CRC << 8) ^ TABLE[(CRC >> 8) ^ byte]
```

### CRC Table Source

The lookup table is hardcoded in the ROM, split across two halves (high and low bytes):

- `ROM[0x3D0637 + i]` → high byte of `TABLE[i]`
- `ROM[0x3D0737 + i]` → low byte of `TABLE[i]`
- `i` ranges 0..255; full table = 256 entries × 16 bits = 512 bytes

Verification samples (first 8 entries):

| i | TABLE[i] |
|---|---|
| 0 | `0x0000` |
| 1 | `0x8911` |
| 2 | `0x1223` |
| 3 | `0x9B32` |
| 4 | `0x2446` |
| 5 | `0xAD57` |
| 6 | `0x3665` |
| 7 | `0xBF74` |

> The values in this ROM table do **not** exactly match what a textbook left-shift CRC-16(poly=0x8911) generator produces. The ROM appears to use either a non-standard variant or a pre-permuted table, so **read the table directly from the ROM** rather than trying to derive it from the polynomial alone.

### Key ROM Functions (for setting Mesen breakpoints)

| Address | Purpose |
|---|---|
| `$D0623` | Single-byte CRC step (inner function processing 1 byte) |
| `$D05F7` | Byte-by-byte accumulation loop |
| `$D5850` | Full validation (magic byte check + CRC compare) |
| `$D57EC` | Load Save main logic (calls `$D5850`) |
| `$D5B3D` | "Press Start" entry point |
| `$FE228` | Generic REPZ MOVSB memcpy |

### Python Implementation

A complete runnable script is in §8. The two core functions:

```python
def load_crc_table(rom_path):
    rom = open(rom_path, 'rb').read()
    return [(rom[0x3D0637 + i] << 8) | rom[0x3D0737 + i] for i in range(256)]

def crc16(data, table, init=0):
    c = init
    for b in data:
        c = ((c << 8) ^ table[((c >> 8) ^ b) & 0xFF]) & 0xFFFF
    return c
```

---

## 5. Character Encoding (Name Fields)

In-game name fields (nicknames, Digimon names) use a custom encoding where **uppercase and lowercase use different offsets**:

```
Uppercase A..Z   →  byte = ASCII − 0x20    (A=0x21, B=0x22, ..., M=0x2D, ..., Z=0x3A)
Lowercase a..z   →  byte = ASCII − 0x23    (a=0x3E, b=0x3F, ..., e=0x42, g=0x44,
                                            i=0x46, m=0x4A, n=0x4B, o=0x4C, p=0x4D,
                                            r=0x4F, t=0x51, u=0x52, v=0x53, y=0x56, z=0x57)
0xFF             →  field terminator
0x00             →  padding
```

### Verification Samples

| Bytes | Decoded |
|---|---|
| `21 21 21 21 2B 2B 2D` | `AAAAKKM` |
| `21 44 52 4A 4C 4B` | `Agumon` |
| `22 46 56 4C 4A 4C 4B` | `Biyomon` |
| `30 52 4D 4D 42 51 4A 4C 4B` | `Puppetmon` |

### Reference Codec

```python
def decode_name(raw_bytes):
    s = ''
    for c in raw_bytes:
        if c == 0xFF or c == 0x00:
            break
        if 0x21 <= c <= 0x3A:
            s += chr(c + 0x20)        # uppercase
        elif 0x3E <= c <= 0x57:
            s += chr(c + 0x23)        # lowercase
        else:
            s += '?'                   # JP / unknown range
    return s

def encode_name(text, length=8):
    out = bytearray()
    for ch in text:
        o = ord(ch)
        if 0x41 <= o <= 0x5A:          # A-Z
            out.append(o - 0x20)
        elif 0x61 <= o <= 0x7A:        # a-z
            out.append(o - 0x23)
        else:
            raise ValueError(f'unsupported char: {ch!r}')
    out.append(0xFF)
    while len(out) < length:
        out.append(0x00)
    return bytes(out[:length])
```

> ⚠️ The WonderSwan system EEPROM uses a **different** encoding for the player's name (A starts at `0x0B`). Not covered here. Japanese names also appear in saves originally created on the JP version (range roughly `0x70..0xCD`), and that encoding is not yet fully reverse-engineered.

---

## 6. Per-Slot Layout

### Slot Layout Conventions

- **Slot 0**: `block + 0x000..+0x047` — the protagonist's fixed Agumon/Biyomon partner pair (story characters, not user-replaceable).
- **Slots 1+**: start at `block + 0x048`, **stride = `0x48` bytes**, laid out contiguously:
  - Slot 1 = `block + 0x048`
  - Slot 2 = `block + 0x090`
  - Slot 3 = `block + 0x0D8`
  - Slot 4 = `block + 0x120`
  - …(continuing until near the end of block data at `block + 0xB22`)
- Each save block can hold ~30+ slots.

### Single Slot Internal Offsets (slot-relative)

| Offset | Size | Purpose |
|---|---|---|
| `+0x00..+0x06` | 7 | Header (includes fresh-capture flag etc.; `+0x01` observed as `01 01` right after capture, cleared to `00 00` after learning a skill or battling) |
| `+0x07` | 1 | **lineage pool count** (suspected evolution-lineage / card-inheritance count, **NOT the learned-skill count shown in the UI**) |
| `+0x08..+0x1B` | 20 | **lineage pool**: 10 entries × 2 bytes = `(digimon_id, byte1)`, unused = `FF 00`. byte1 observed values 1..9, suspected "level / generation distance" |
| `+0x1C` | 1 | **active flag** (`01` = slot has data, `00` = empty slot) |
| `+0x1D` | 1 | **species ID** (which Digimon this slot is; uses a different numbering scheme than skill IDs) |
| `+0x1E..+0x25` | 8 | **name** (up to 7 chars + `0xFF` terminator, remainder `0x00` padding; encoding per §5) |
| `+0x26..+0x3F` | 26 | stat block (HP/PP/ATK/DEF etc., partially mapped, not fully decomposed) |
| `+0x40..+0x41` | 2 | **EXP (LE16)** |
| **`+0x42`** | 1 | ⭐ **learned-skill count** (the number visible in the UI, 0..5) |
| **`+0x43..+0x47`** | 5 | ⭐ **learned-skill list**: up to 5 entries, each a 1-byte skill ID, unused positions `0x00`. The first entry (`+0x43`) = **the form currently displayed on the main screen** |

### Modifying Skills — These Are the Only 6 Bytes You Need

To make a Digimon learn certain skills, **only modify `+0x42` (count) and `+0x43..+0x47` (list)** — leave `+0x07/+0x08..` (the lineage pool) alone:

- `+0x42` = how many skills they should know (0..5)
- `+0x43` = first skill ID (also the displayed form)
- `+0x44..+0x47` = skills 2..5; pad unused positions with `0x00`

### Important Rules

1. **There is no "mirror" concept.** What may look like a mirror around `+0x97/+0x98` is actually slot 2 (the next Digimon) — stride is `0x48`.
2. The lineage pool at `+0x07/+0x08..` does **not** affect the UI's "learned skills" display, but its semantics aren't fully confirmed — best to leave it alone.
3. Cap is 5 (the slot's list region is only 5 bytes). `+0x42 > 5` is untested.
4. The first entry = currently displayed form on the main screen. Put the strongest / preferred form there.
5. Both save blocks (`$6000` and `$6B29`) must be written in sync.

### Slot 1 Absolute Offsets (the Veedramon partner)

In practice the most commonly modified slot is slot 1 (the player's main partner Veedramon). Absolute positions:

| Absolute offset (Block 0) | Purpose |
|---|---|
| `+0x064` | active flag |
| `+0x065` | species ID (Veedramon = `0x4F`) |
| `+0x066..+0x06D` | name |
| `+0x088..+0x089` | EXP LE16 |
| **`+0x08A`** | **learned-skill count** |
| **`+0x08B..+0x08F`** | **learned-skill list** |

Block 1 corresponding positions = the above + `0xB29` (e.g., `+0x08A` → `+0x6BB3`).

---

## 7. Digimon / Skill ID Table

The string table starts at ROM `$371349`. **Index = skill ID** (zero-based):

| ID | Digimon |
|---|---|
| `0x00` | Greymon |
| `0x01` | MetalGreymon |
| `0x02` | WarGreymon |
| `0x03` | Birdramon |
| `0x04` | Garudamon |
| `0x05` | Garurumon |
| `0x06` | WereGarurumon |
| `0x07` | MetalGarurumon |
| `0x08` | Kabuterimon |
| `0x09` | MegaKabuterimon |
| `0x0A` | Togemon |
| `0x0B` | Lillymon |
| `0x0C` | Ikkakumon |
| `0x0D` | Zudomon |
| `0x0E` | Angemon |
| `0x0F` | MagnaAngemon |
| `0x10` | Angewomon |
| `0x11` | Magnadramon |
| `0x12` | Pukumon |
| `0x13` | MetalSeadramon |
| `0x14` | AeroVeedramon |
| `0x15` | Dragomon |
| `0x16` | Divermon |
| `0x17` | LadyDevimon |
| `0x18` | MarineDevimon |
| `0x19` | SkullGreymon |
| `0x1A` | Mammothmon |
| `0x1B` | SkullMammothmon |
| `0x1C` | SkullMeramon |
| `0x1D` | Blossomon |
| `0x1E` | MegaSeadramon |
| `0x1F` | Jijimon |
| `0x20` | Digitamamon |
| `0x21` | Phantomon |
| `0x22` | ExTyrannomon |
| `0x23` | Jagamon |
| `0x24` | Monzaemon |
| `0x25` | Vademon |
| `0x26` | Cherrymon |
| `0x27` | WaruMonzaemon |
| `0x28` | Piximon |
| `0x29` | Datamon |
| `0x2A` | SaberLeomon |
| `0x2B` | Gryphonmon |
| `0x2C` | ShogunGekomon |
| `0x2D` | Okuwamon |
| `0x2E` | Giromon |
| `0x2F` | MarineAngemon |
| `0x30` | MetalEtemon |
| `0x31` | Garbagemon |
| `0x32` | Boltmon |
| `0x33` | Asuramon |
| `0x34` | Brachiomon |
| `0x35` | Whamon |
| `0x36` | Mamemon |
| `0x37` | MetalMamemon |
| `0x38` | BigMamemon |
| `0x39` | Megadramon |
| `0x3A` | Andromon |
| `0x3B` | Scorpiomon |
| `0x3C` | **Puppetmon** |
| `0x3D` | Pumpkinmon |
| `0x3E` | Deramon |
| `0x3F` | Triceramon |
| `0x40` | MetalTyrannomon |
| `0x41` | Knightmon |
| `0x42` | SkulSatamon |
| `0x43` | KingEtemon |
| `0x44` | VenomMyotismon |
| `0x45` | Diaboromon |
| `0x46` | Apokarimon |
| `0x47` | **Omegamon** |
| `0x48` | **Goldramon** |
| `0x49` | (Foxfire — special table handling, beyond the main name table) |

> IDs `0x00..0x48` are all valid and display correctly. `0x49+` can still be written and read, but display is broken (the name table handling falls apart).

### Known Species IDs (slot `+0x1D`)

| Species ID | Digimon |
|---|---|
| `0x02` | Agumon (protagonist stub) |
| `0x4F` | Veedramon |

> Species IDs and skill IDs are **separate numbering schemes** (overlapping ranges, different meanings). The full species ID table is incomplete. Other species IDs observed in real saves include `0x1A`, `0x27`, `0x2C`, but their corresponding Digimon names are not yet confirmed.

---

## 8. Python Toolkit (Self-Contained)

This repo ships [`add_omega_gold.py`](add_omega_gold.py), which is the script below — a complete, runnable tool that:

- Loads the CRC table from the ROM
- Scans the save for all slots of a given species (default: Veedramon)
- Interactively asks which one(s) you want to patch
- Auto-adds skills (appends if there's room; asks which existing skill to overwrite if not)
- Writes both save blocks in sync and recomputes CRCs
- Outputs a new file

> To just run it, see [README → Using add_omega_gold.py](README.md#using-add_omega_goldpy). The full source below is the same script embedded inline so it can be copy-pasted standalone.

```python
"""
Digimon Anode/Cathode Tamer (Veedramon Version, HK Color) save patcher.
Usage: edit ROM_PATH, SRC, DST below; then `python add_omega_gold.py`.
"""
import os
import sys

# ===== EDIT THESE =====
ROM_PATH = 'path/to/Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc'
SRC      = 'path/to/your_save.sav'
DST      = 'path/to/output_save.sav'

# Skills you want to add to each found Veedramon (any IDs from §7):
SKILLS_TO_ADD = (0x47, 0x48)   # Omegamon, Goldramon
TARGET_SPECIES = 0x4F          # Veedramon
# ======================

# --- Constants ---
LEARN_LIST_MAX  = 5
SLOT_STRIDE     = 0x48
SLOT_AREA_START = 0x048   # slot 0 (Agumon/Biyomon) is 0x000..0x047; slot 1+ start here
BLOCKS          = (0x6000, 0x6B29)
BLOCK_DATA_LEN  = 0xB1F

SLOT_SPECIES        = 0x1D
SLOT_NAME           = 0x1E
SLOT_NAME_LEN       = 8
SLOT_LEARN_COUNT    = 0x42
SLOT_LEARN_LIST     = 0x43

NAMES = {
    0x00:'Greymon',0x01:'MetalGreymon',0x02:'WarGreymon',0x03:'Birdramon',
    0x04:'Garudamon',0x05:'Garurumon',0x06:'WereGarurumon',0x07:'MetalGarurumon',
    0x08:'Kabuterimon',0x09:'MegaKabuterimon',0x0A:'Togemon',0x0B:'Lillymon',
    0x0C:'Ikkakumon',0x0D:'Zudomon',0x0E:'Angemon',0x0F:'MagnaAngemon',
    0x10:'Angewomon',0x11:'Magnadramon',0x12:'Pukumon',0x13:'MetalSeadramon',
    0x14:'AeroVeedramon',0x15:'Dragomon',0x16:'Divermon',0x17:'LadyDevimon',
    0x18:'MarineDevimon',0x19:'SkullGreymon',0x1A:'Mammothmon',0x1B:'SkullMammothmon',
    0x1C:'SkullMeramon',0x1D:'Blossomon',0x1E:'MegaSeadramon',0x1F:'Jijimon',
    0x20:'Digitamamon',0x21:'Phantomon',0x22:'ExTyrannomon',0x23:'Jagamon',
    0x24:'Monzaemon',0x25:'Vademon',0x26:'Cherrymon',0x27:'WaruMonzaemon',
    0x28:'Piximon',0x29:'Datamon',0x2A:'SaberLeomon',0x2B:'Gryphonmon',
    0x2C:'ShogunGekomon',0x2D:'Okuwamon',0x2E:'Giromon',0x2F:'MarineAngemon',
    0x30:'MetalEtemon',0x31:'Garbagemon',0x32:'Boltmon',0x33:'Asuramon',
    0x34:'Brachiomon',0x35:'Whamon',0x36:'Mamemon',0x37:'MetalMamemon',
    0x38:'BigMamemon',0x39:'Megadramon',0x3A:'Andromon',0x3B:'Scorpiomon',
    0x3C:'Puppetmon',0x3D:'Pumpkinmon',0x3E:'Deramon',0x3F:'Triceramon',
    0x40:'MetalTyrannomon',0x41:'Knightmon',0x42:'SkulSatamon',0x43:'KingEtemon',
    0x44:'VenomMyotismon',0x45:'Diaboromon',0x46:'Apokarimon',0x47:'Omegamon',
    0x48:'Goldramon',
}
def name_of(b): return NAMES.get(b, f'?{b:02X}')

def decode_name(raw):
    s = ''
    for c in raw:
        if c == 0xFF or c == 0x00: break
        if 0x21 <= c <= 0x3A: s += chr(c + 0x20)
        elif 0x3E <= c <= 0x57: s += chr(c + 0x23)
        else: s += '?'
    return s

# --- CRC-16 ---
def load_crc_table(rom_path):
    rom = open(rom_path, 'rb').read()
    return [(rom[0x3D0637 + i] << 8) | rom[0x3D0737 + i] for i in range(256)]

def crc16(data, tbl, init=0):
    c = init
    for b in data:
        c = ((c << 8) ^ tbl[((c >> 8) ^ b) & 0xFF]) & 0xFFFF
    return c

def fix_save(data, tbl):
    """Recompute and write CRCs for both save blocks. Call after any modification."""
    data = bytearray(data)
    for base in BLOCKS:
        length = data[base + 1] | (data[base + 2] << 8)
        body = bytes(data[base + 1 : base + 1 + length + 3])
        c = crc16(body, tbl)
        data[base + 4 + length] = (c >> 8) & 0xFF      # big-endian high byte
        data[base + 5 + length] = c & 0xFF             # big-endian low byte
    return bytes(data)

# --- Slot scanning ---
def find_slots(data, base, species):
    out = []
    s = base + SLOT_AREA_START
    end = base + 1 + BLOCK_DATA_LEN
    while s + SLOT_STRIDE <= end:
        if data[s + SLOT_SPECIES] == species:
            out.append({
                'block_offset': s - base,
                'name': decode_name(data[s + SLOT_NAME : s + SLOT_NAME + SLOT_NAME_LEN]),
                'learn_count': data[s + SLOT_LEARN_COUNT],
                'learn_list':  list(data[s + SLOT_LEARN_LIST : s + SLOT_LEARN_LIST + LEARN_LIST_MAX]),
            })
        s += SLOT_STRIDE
    return out

# --- Per-slot patch planning ---
def plan_patch(v, skills_to_add):
    current = list(v['learn_list'][:v['learn_count']])
    free = LEARN_LIST_MAX - len(current)
    wants = [s for s in skills_to_add if s not in current]

    print(f'  current ({len(current)}/{LEARN_LIST_MAX}): '
          f'{", ".join(name_of(b) for b in current) or "(none)"}')

    if not wants:
        print('  already knows all target skills, skip.')
        return None

    print(f'  to add: {", ".join(name_of(s) for s in wants)}   free slots: {free}')

    if len(wants) <= free:
        new_list = current + wants
        new_list += [0x00] * (LEARN_LIST_MAX - len(new_list))
        new_count = len(current) + len(wants)
        print(f'  -> append. result: {", ".join(name_of(b) for b in new_list[:new_count])}')
        return new_count, new_list

    overwrite_n = len(wants) - free
    print(f'  not enough room; pick {overwrite_n} existing skill(s) to OVERWRITE:')
    for i, sk in enumerate(current):
        print(f'    [{i}] {name_of(sk)}')
    chosen = []
    while len(chosen) < overwrite_n:
        raw = input(f'    overwrite index #{len(chosen)+1} of {overwrite_n}: ').strip()
        try: pi = int(raw)
        except ValueError: print('    invalid'); continue
        if pi < 0 or pi >= len(current): print('    out of range'); continue
        if pi in chosen: print('    already picked'); continue
        chosen.append(pi)

    new_list = list(current)
    for w in wants[:free]:
        new_list.append(w)
    for n, pi in enumerate(chosen):
        new_list[pi] = wants[free + n]
    new_list += [0x00] * (LEARN_LIST_MAX - len(new_list))
    new_count = len(current) + free
    print(f'  -> patched. result: {", ".join(name_of(b) for b in new_list[:new_count])}')
    return new_count, new_list

def main():
    if not os.path.exists(SRC): sys.exit(f'ERROR: save not found: {SRC}')
    if not os.path.exists(ROM_PATH): sys.exit(f'ERROR: ROM not found: {ROM_PATH}')

    data = bytearray(open(SRC, 'rb').read())
    if len(data) != 0x8000:
        sys.exit(f'ERROR: save size {len(data)}, expected 32768')

    tbl = load_crc_table(ROM_PATH)
    veeds_b0 = find_slots(data, 0x6000, TARGET_SPECIES)
    veeds_b1 = find_slots(data, 0x6B29, TARGET_SPECIES)

    if not veeds_b0:
        print(f'No species 0x{TARGET_SPECIES:02X} found.'); return
    if [v['block_offset'] for v in veeds_b0] != [v['block_offset'] for v in veeds_b1]:
        print('WARNING: blocks do not mirror; using block 0 layout.')

    print(f'Found {len(veeds_b0)} target slot(s):\n')
    for i, v in enumerate(veeds_b0):
        learn = ', '.join(name_of(b) for b in v['learn_list'][:v['learn_count']]) or '(none)'
        print(f'  [{i}] @block+0x{v["block_offset"]:03X}  name="{v["name"]}"  '
              f'learned ({v["learn_count"]}/{LEARN_LIST_MAX}): {learn}')

    sel = input('\nPatch which? (number, "all", or empty to abort): ').strip().lower()
    if not sel: print('Aborted.'); return
    if sel == 'all':
        targets = list(range(len(veeds_b0)))
    else:
        try: targets = [int(s) for s in sel.replace(',', ' ').split()]
        except ValueError: print('Invalid input.'); return
        if any(t < 0 or t >= len(veeds_b0) for t in targets):
            print('Out of range.'); return

    plans = {}
    for idx in targets:
        v = veeds_b0[idx]
        print(f'\n--- [{idx}] @block+0x{v["block_offset"]:03X} "{v["name"]}" ---')
        plan = plan_patch(v, SKILLS_TO_ADD)
        if plan is not None:
            plans[v['block_offset']] = plan

    if not plans: print('\nNothing to write.'); return

    for offset, (new_count, new_list) in plans.items():
        for base in BLOCKS:
            slot_abs = base + offset
            data[slot_abs + SLOT_LEARN_COUNT] = new_count
            for i in range(LEARN_LIST_MAX):
                data[slot_abs + SLOT_LEARN_LIST + i] = new_list[i]

    fixed = fix_save(bytes(data), tbl)
    open(DST, 'wb').write(fixed)
    print(f'\nWrote: {DST}')
    v = bytearray(fixed)
    for base in BLOCKS:
        length = v[base+1] | (v[base+2]<<8)
        crc_stored = (v[base+4+length] << 8) | v[base+5+length]
        crc_calc = crc16(bytes(v[base+1 : base+1+length+3]), tbl)
        ok = 'OK' if crc_stored == crc_calc else 'BAD'
        print(f'  block @0x{base:04X}: CRC {crc_stored:04X} ({ok})')

if __name__ == '__main__':
    main()
```

> Key helper: `fix_save(data, tbl)` — call this once after any byte changes; it computes the CRCs for both blocks for you.

---

## 9. Common Modification Recipes

The following examples assume you've already done `data = bytearray(open(SRC,'rb').read())` and `tbl = load_crc_table(ROM_PATH)`.

### 9.1 Replace the Single Learned Skill on Slot 1 (Veedramon Partner)

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x01     # learn count = 1
    data[base + 0x8B] = 0x47     # learned = Omegamon (also displayed form)
    for i in range(1, 5):
        data[base + 0x8B + i] = 0x00
fixed = fix_save(bytes(data), tbl)
open(DST,'wb').write(fixed)
```

### 9.2 Make Slot 1 Veedramon Learn Three Skills Simultaneously

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x03
    data[base + 0x8B] = 0x47     # Omegamon (displayed on main screen)
    data[base + 0x8C] = 0x3C     # Puppetmon
    data[base + 0x8D] = 0x48     # Goldramon
    data[base + 0x8E] = 0x00
    data[base + 0x8F] = 0x00
fixed = fix_save(bytes(data), tbl)
open(DST,'wb').write(fixed)
```

### 9.3 Modify Any Slot (General Formula)

Absolute position of arbitrary slot N (N ≥ 1):

```python
SLOT_BASE = 0x048 + (N - 1) * 0x48     # block-relative

for base in (0x6000, 0x6B29):
    s = base + SLOT_BASE
    data[s + 0x42] = count             # learned count 0..5
    data[s + 0x43] = first_skill_id    # first (also displayed)
    data[s + 0x44] = second_skill_id
    # ... up to +0x47
```

### 9.4 Find All Slots of a Given Species

```python
for base in (0x6000, 0x6B29):
    s = base + 0x048
    while s + 0x48 <= base + 1 + 0xB1F:
        if data[s + 0x1D] == 0x4F:           # 0x4F = Veedramon
            name = decode_name(data[s+0x1E : s+0x26])
            cnt  = data[s + 0x42]
            lst  = data[s+0x43 : s+0x48]
            print(f'block 0x{base:04X} slot @+0x{s-base:03X}  "{name}"  '
                  f'count={cnt}  list={list(lst)}')
        s += 0x48
```

### 9.5 Switch Displayed Form Without Touching Other Learned Skills

Just swap `+0x43` (the first entry of the learned list) with one of the existing entries:

```python
def set_display_form(data, slot_base, target_skill_id):
    """Move target_skill_id to position 0 of the learned list (= displayed form).
    target_skill_id must already be in the learned list."""
    for base in (0x6000, 0x6B29):
        s = base + slot_base
        cnt = data[s + 0x42]
        lst = list(data[s + 0x43 : s + 0x48])
        if target_skill_id not in lst[:cnt]:
            raise ValueError('target skill not in learned list')
        idx = lst.index(target_skill_id)
        lst[0], lst[idx] = lst[idx], lst[0]
        for i in range(5):
            data[s + 0x43 + i] = lst[i]
```

---

## 10. Modification Checklist

After modifying any slot's skills, walk through this list:

- [ ] You touched `slot+0x42` (count) and `slot+0x43..+0x47` (list), NOT `slot+0x07/+0x08..` (the lineage pool)
- [ ] count value equals the number of valid (non-`0x00`) entries before the terminator
- [ ] First list entry (`slot+0x43`) is the form you want to display on the main screen
- [ ] **Save Block 0** (`$6000`) bytes updated
- [ ] **Save Block 1** (`$6B29`) bytes updated **in sync** (both blocks must be identical)
- [ ] Called `fix_save(data, tbl)` to recompute both block CRCs (big-endian write-back)
- [ ] Three sentinel bytes (`$4000`, `$4FC2`, `$7FFF`) still = `0`
- [ ] Output file size = 32768 bytes
- [ ] Magic bytes preserved: each block `+0x000` = `0x02`, `+0x003+len` = `0x03`

If all of the above hold, both emulators and real hardware will accept the save.

---

## 11. Partially Solved / Open Questions

### Solved ✅

- Character encoding (different offsets for upper/lower case)
- Slot structure (stride `0x48`, contiguous slots 0..N) and all UI-relevant fields
- **The actual "learned skills" field**: `slot+0x42` (count) + `slot+0x43..+0x47` (list, max 5)
- Skill ID table (73 entries)
- Partial species ID mapping (`0x02`=Agumon, `0x4F`=Veedramon; `0x1A/0x27/0x2C` etc. observed in player saves)
- CRC-16 algorithm, coverage range, storage format
- End-to-end skill modification workflow (single-slot, multi-slot)
- Dual save block sync writes
- Sentinel byte positions and check logic (black-box-confirmed)

### Partially Solved ⚠️

- **Lineage pool (`slot+0x07/+0x08..+0x1B`) precise meaning**: byte1 observed values 1..9, possibly "evolution-lineage level / card-inheritance distance". Modifying it doesn't affect UI display and doesn't crash, but semantics aren't confirmed.
- **Stat block** field meanings (EXP@`+0x40` LE16 confirmed; cur HP/PP/VP roughly mapped, but max fields and ATK/DEF/STR not yet identified).
- **CRC table doesn't match standard poly-0x8911 derivation**: ROM possibly uses a pre-permuted or non-standard variant; for now we just read directly from ROM.

### Unsolved ❓

- Full species ID table (73+ Digimon, only 2 species IDs confirmed)
- Precise meaning of lineage pool byte1
- Many other fields in the save block data area (money, progress flags, map position, bestiary, DigiBeetle settings, etc.)
- True meaning of slot 0's "Agumon + Biyomon" record (suspected fixed story partner pair)
- Why the name table breaks at ID `0x49+` / whether Foxfire is a real skill
- BIOS's exact check logic for the three sentinel bytes (why ≠ 0 causes refusal)
- Whether the learned-list cap really is 5 (limited by the 5-byte slot+0x43..+0x47 region)
- The game's *learning* path cap (black-box observation suggests ≤ 5; patching to 5 works; > 5 untested)

---

## 12. Reverse Engineering History

For posterity, the reverse-engineering journey:

1. **Diff three legitimate saves** (Agumon / Veedramon / Puppetmon) → derived slot structure, skill-slot layout, character encoding
2. **ROM string-table search** → extracted 73 Digimon names; index = skill ID
3. **Direct patch failed** → confirmed checksum protection
4. **Black-box single-byte tests (16 files)** → identified sentinel bytes and "per-bank apparent fallback" behavior
5. **Algorithm brute force** → byte sum / XOR / various standard CRCs all failed → not a common algorithm
6. **Mesen debugger** breakpoints traced the Load Save flow:
   - `$D5B3D` (Start entry) → `$D57EC` (dispatcher) → `$D5850` (validation) → `$D05F7` (CRC loop) → `$D0623` (CRC step)
7. From `$D0623` worked back to find the CRC table → linear ROM scan → located the 256+256 byte table at `0x3D0637`
8. **Reverse-derived polynomial = `0x8911`**, recurrence formula consistent → CRC fully cracked
9. **First patch attempt** modified the pool at `+0x50` and recomputed CRC → loaded OK but display didn't change → initially thought we missed `+0x8B`
10. **Added `+0x8B`** and the main screen showed Omegamon — **falsely concluded success** and wrote it into the doc
11. **Player reported** "actually only 1 skill is learned" → re-diffed a player's normal save (multiple same-named Veedramons in different learning states) → discovered what we thought was "pool + mirror" was actually two adjacent Digimon → **the real learned-skills field is at `slot+0x42/+0x43..+0x47`**
12. After correction, the patch produced UI-correct multi-skill display → format fully cracked

> Lesson: black-box experimentation can easily mislead you when "the main screen displays skill X" looks like "this Digimon learned skill X". To verify learned skills, navigate to the **skill / form list** menu — don't trust the main screen alone.

---

## Appendix A: Field Quick-Reference

```
SRAM 32 KB
├─ $0000-$09FF     System / BIOS
├─ $0A00-$3FFF     working memory (don't touch)
├─ $4000           sentinel = 0  ⚠
├─ $4001-$4FBF     global shared
├─ $4FC2           sentinel = 0  ⚠
├─ $4FC3-$5FFD     padding
├─ $6000-$6B26     Save Block 0    ← CRC-protected
│   ├─ +0x000      magic1 = 0x02
│   ├─ +0x001..2   length = 0x0B1F (LE16)
│   ├─ +0x003..    data
│   │   ├─ +0x000..+0x047   slot 0 (Agumon/Biyomon protagonist stub)
│   │   ├─ +0x048..+0x08F   slot 1 ← default Veedramon position
│   │   │   ├─ +0x07         lineage pool count (NOT the learned skills!)
│   │   │   ├─ +0x08..+0x1B  lineage pool 10×2 bytes
│   │   │   ├─ +0x1C         active flag (0x01)
│   │   │   ├─ +0x1D         species ID
│   │   │   ├─ +0x1E..+0x25  name
│   │   │   ├─ +0x40..+0x41  EXP LE16
│   │   │   ├─ +0x42         ⭐ learned-skill count (0..5)
│   │   │   └─ +0x43..+0x47  ⭐ learned-skill list
│   │   └─ +0x090, +0x0D8, ...   slot 2, 3, ...   (stride 0x48)
│   ├─ +0xB1F+1   magic2 = 0x03
│   └─ +0xB20..21 CRC-16 BE
├─ $6B29-$764D     Save Block 1 (mirrors Block 0)
├─ $764E-$7FFE     padding
└─ $7FFF           sentinel = 0  ⚠
```

---

Document version: empirically reproducible; CRC and multi-slot patching verified on emulator. Forks, improvements, and contributions toward the open questions are welcome.
