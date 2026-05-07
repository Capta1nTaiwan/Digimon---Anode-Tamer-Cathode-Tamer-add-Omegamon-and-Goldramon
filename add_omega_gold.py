"""
Digimon Anode/Cathode Tamer (Veedramon Version, HK Color) save patcher.

Scans a save for every slot whose species ID matches TARGET_SPECIES (default
Veedramon, 0x4F) and adds SKILLS_TO_ADD (default Omegamon + Goldramon) to each
chosen slot's learned-skill list.

Logic per match:
  - Each slot's learned list holds up to 5 skills (slot+0x42 count, slot+0x43..+0x47 list).
  - If all target skills are already learned, skip.
  - If room is sufficient, append.
  - Otherwise, list current learned skills and ask which to overwrite.

Both save blocks (0x6000 and 0x6B29) are patched in sync, then CRC is recomputed.

Before running:
  1. Set ROM_PATH to your own legal dump of the Veedramon Version ROM (.wsc, 4 MB).
  2. Optionally change SRC / DST. By default SRC points to the reference
     save shipped alongside this script and DST writes to ./output.sav.

Then:
    python add_omega_gold.py
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ===== EDIT THESE =====
# Path to your own legal dump of the original ROM (4 MB .wsc).
# The script reads the CRC-16 lookup table from inside the ROM.
ROM_PATH = r'path/to/Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc'

# Source save (32768 bytes). Defaults to the reference save in this folder.
SRC = os.path.join(SCRIPT_DIR, 'Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).sav')

# Output save. Will be created next to this script by default.
DST = os.path.join(SCRIPT_DIR, 'output.sav')

# Skills you want to add to each found slot (any IDs from the Digimon ID table).
SKILLS_TO_ADD = (0x47, 0x48)   # Omegamon, Goldramon

# Species ID to target. 0x4F = Veedramon.
TARGET_SPECIES = 0x4F
# ======================

# --- Constants ---
LEARN_LIST_MAX  = 5
SLOT_STRIDE     = 0x48
SLOT_AREA_START = 0x048   # slot 0 (Agumon/Biyomon) is 0x000..0x047; slot 1+ start here
BLOCKS          = (0x6000, 0x6B29)
BLOCK_DATA_LEN  = 0xB1F   # body length per save block

# Slot-relative offsets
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
    matches_b0 = find_slots(data, 0x6000, TARGET_SPECIES)
    matches_b1 = find_slots(data, 0x6B29, TARGET_SPECIES)

    if not matches_b0:
        print(f'No species 0x{TARGET_SPECIES:02X} found.'); return
    if [v['block_offset'] for v in matches_b0] != [v['block_offset'] for v in matches_b1]:
        print('WARNING: blocks do not mirror; using block 0 layout.')

    print(f'Found {len(matches_b0)} target slot(s):\n')
    for i, v in enumerate(matches_b0):
        learn = ', '.join(name_of(b) for b in v['learn_list'][:v['learn_count']]) or '(none)'
        print(f'  [{i}] @block+0x{v["block_offset"]:03X}  name="{v["name"]}"  '
              f'learned ({v["learn_count"]}/{LEARN_LIST_MAX}): {learn}')

    sel = input('\nPatch which? (number, "all", or empty to abort): ').strip().lower()
    if not sel: print('Aborted.'); return
    if sel == 'all':
        targets = list(range(len(matches_b0)))
    else:
        try: targets = [int(s) for s in sel.replace(',', ' ').split()]
        except ValueError: print('Invalid input.'); return
        if any(t < 0 or t >= len(matches_b0) for t in targets):
            print('Out of range.'); return

    plans = {}
    for idx in targets:
        v = matches_b0[idx]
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
