# Digimon: Anode Tamer & Cathode Tamer — Veedramon Version (HK Color)
## Save File Format & Modification Guide

對應 ROM：`Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc`（4 MB，WonderSwan Color 卡帶）

本文件涵蓋已實證可重現的所有結構：SRAM 配置、Save Block 與 CRC-16 保護、Slot 內部欄位、Digimon ID 表、字符編碼、修改流程，以及自含的 Python 工具。任何能讀寫二進制與執行 Python 的人都能照本文修改存檔。

---

## 目錄

1. [概觀與你需要的東西](#1-概觀與你需要的東西)
2. [SRAM 32 KB 記憶體配置](#2-sram-32-kb-記憶體配置)
3. [Save Block 結構（CRC 保護區）](#3-save-block-結構crc-保護區)
4. [CRC-16 演算法](#4-crc-16-演算法)
5. [字符編碼（名字欄位）](#5-字符編碼名字欄位)
6. [Slot 內部 Layout](#6-slot-內部-layout)
7. [Digimon / 技能 ID 表](#7-digimon--技能-id-表)
8. [Python 工具（自含）](#8-python-工具自含)
9. [常見修改範例](#9-常見修改範例)
10. [修改檢查清單](#10-修改檢查清單)
11. [部分解 / 未解項目](#11-部分解--未解項目)
12. [破解歷程](#12-破解歷程)

---

## 1. 概觀與你需要的東西

| 你需要 | 說明 |
|---|---|
| 原版 ROM（4 MB `.wsc`）| 用來提供 CRC-16 lookup table（在 ROM 內 `0x3D0637`/`0x3D0737`）。你要自備合法 dump |
| SRAM dump（`.sav`，**32768 bytes 整**）| 卡帶存檔本體。從你的卡帶或模擬器存檔 dump |
| Python 3.8+ | 跑修改腳本 |
| 任意 WSC 模擬器 | 驗證修改後存檔可載入 |

**注意**：`.ieeprom`（2 KB）是 WSC 主機 EEPROM（玩家姓名/生日/語言），跟遊戲存檔無關，本文不處理。

---

## 2. SRAM 32 KB 記憶體配置

整個 32 KB SRAM 分區：

| 範圍 | 用途 | 是否受 CRC 保護 |
|---|---|---|
| `$0000-$09FF` | 系統 / WSC BIOS / 進度 magic | 否（fallback 容忍）|
| `$0A00-$1FFF` | **Working memory**（執行時的 active state，含 slot 表）| 否（載入時被覆寫）|
| `$2000-$3FFF` | Working memory 第二份（疑似 cache / DigiVice 鏡像）| 否 |
| `$4000` | **Sentinel byte，必須 = 0** | 全域檢查 |
| `$4001-$4FBF` | 全域共享資料（settings / bestiary / 旗標）| 部分 |
| `$4FC2` | **Sentinel byte，必須 = 0** | 全域檢查 |
| `$4FC3-$5FFD` | 中段 padding | 否 |
| **`$6000-$6B26`** | **Save Block 0（CRC 保護）** | ✅ **CRC** |
| **`$6B29-$764D`** | **Save Block 1（rotation backup，內容相同）** | ✅ **CRC** |
| `$764E-$7FFE` | 中段 padding | 否 |
| `$7FFF` | **Sentinel byte，必須 = 0** | 全域檢查 |

### 三個 Sentinel Byte

`$4000`、`$4FC2`、`$7FFF` 三個 byte **必須維持為 `0`**。動了 BIOS/卡帶會拒讀（連標題都看不到存檔），這是全域硬性檢查。

### 為什麼有兩個 Save Block

`$6000` 與 `$6B29` 是同一份 save 的雙備份（rotation backup）。兩個 block 內容**完全相同**，遊戲會挑 CRC 正確且新的那個。修改時**兩個都要同步更新並重算 CRC**，否則遊戲會載入舊的、或拒讀。

Bank stride = `$6B29 - $6000 = $0B29` (2857 bytes)

> Working memory（`$0A00-$3FFF`）改了沒影響 — 載入時會被 save block 覆寫。CRC 只算 save block，不算 working memory。

---

## 3. Save Block 結構（CRC 保護區）

每個 save block 的 layout：

| Offset | Size | 內容 |
|---|---|---|
| `+0x000` | 1 | **Magic 1** = `$02` |
| `+0x001..+0x002` | 2 | length（LE16）— 觀察值固定 = `$0B1F` (2847) |
| `+0x003..+0x003+len-1` | length | data（serialized 遊戲狀態，slot 在此區內）|
| `+0x003+len` | 1 | **Magic 2** = `$03` |
| `+0x004+len..+0x005+len` | 2 | **CRC-16（BIG-ENDIAN）** |

兩個 block 的絕對位置：

| Bank | base | data 範圍 | magic2 位置 | CRC 位置 |
|---|---|---|---|---|
| Block 0 | `$6000` | `$6003-$6B21` | `$6B22` | `$6B23-$6B24` |
| Block 1 | `$6B29` | `$6B2C-$764A` | `$764B` | `$764C-$764D` |

**CRC 涵蓋範圍** = `length + 3 bytes`（從 `+0x001` 到 `+0x003+len` 含 magic2，**不含**最後的 CRC bytes 本身）。

**CRC 在記憶體中以 BIG-ENDIAN 16-bit 寫入**（少見，因為 V30MZ CPU 是 little-endian）。

---

## 4. CRC-16 演算法

### 規格

- 多項式（polynomial）= **`0x8911`**
- 初始值（init）= **`0x0000`**
- byte-at-a-time 表格化（table-driven），**左移式**（不是常見的右移 reflected 變體）
- 寫回時 **big-endian**

### 遞推公式

```
CRC = (CRC << 8) ^ TABLE[(CRC >> 8) ^ byte]
```

### CRC Table 來源

Lookup table 直接寫死在 ROM 裡，分高低 byte 兩段：

- `ROM[0x3D0637 + i]` → table 第 i 項的高 byte
- `ROM[0x3D0737 + i]` → table 第 i 項的低 byte
- i 範圍 0..255，整張表 256 entries × 16 bit = 512 bytes

驗證樣本（前 8 entries）：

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

> 這張表的數值跟標準左移式 CRC-16(poly=0x8911) 推出來的 table 不完全吻合（疑似 ROM 用了某種特殊變體或預先打散的表），所以**直接從 ROM 讀比較可靠**，不要試圖純從 polynomial 推。

### 關鍵 ROM 函式（Mesen debugger 設斷點用）

| 位址 | 用途 |
|---|---|
| `$D0623` | 單 byte CRC step（一次處理 1 byte 的 inner function）|
| `$D05F7` | byte-by-byte 累加 loop |
| `$D5850` | 完整驗算（含 magic byte 檢查 + CRC 比對）|
| `$D57EC` | Load Save 主邏輯（呼叫 `$D5850`）|
| `$D5B3D` | 「按 Start」入口 |
| `$FE228` | REPZ MOVSB 通用 memcpy |

### Python 實作

完整可跑的程式碼在 §8。核心兩個函式：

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

## 5. 字符編碼（名字欄位）

遊戲內名字欄位（暱稱、Digimon 名）使用自家編碼，**大小寫使用不同偏移**：

```
Uppercase A..Z   →  byte = ASCII − 0x20    (A=0x21, B=0x22, ..., M=0x2D, ..., Z=0x3A)
Lowercase a..z   →  byte = ASCII − 0x23    (a=0x3E, b=0x3F, ..., e=0x42, g=0x44,
                                            i=0x46, m=0x4A, n=0x4B, o=0x4C, p=0x4D,
                                            r=0x4F, t=0x51, u=0x52, v=0x53, y=0x56, z=0x57)
0xFF             →  字段結束標記
0x00             →  padding
```

### 驗證樣本

| Bytes | 解碼 |
|---|---|
| `21 21 21 21 2B 2B 2D` | `AAAAKKM` |
| `21 44 52 4A 4C 4B` | `Agumon` |
| `22 46 56 4C 4A 4C 4B` | `Biyomon` |
| `30 52 4D 4D 42 51 4A 4C 4B` | `Puppetmon` |

### 編解碼參考實作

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

> ⚠️ WSC 主機 EEPROM 的玩家姓名用**另一套**編碼（A=0x0B 起），不是同一套。本文不處理。日文名字在 Veedramon 版存檔中也會出現（玩家原始為日版），編碼不同（範圍 `0x70..0xCD` 之類），目前未完全解。

---

## 6. Slot 內部 Layout

### Slot 配置原則

- **Slot 0**：`block + 0x000..+0x047` — 主角的 Agumon/Biyomon 雙固定夥伴（劇情角色，玩家不可置換）
- **Slot 1+**：`block + 0x048` 起，**stride = `0x48` bytes**，依序連續排列：
  - Slot 1 = `block + 0x048`
  - Slot 2 = `block + 0x090`
  - Slot 3 = `block + 0x0D8`
  - Slot 4 = `block + 0x120`
  - …（直到接近 block data 區末端 `block + 0xB22`）
- 每個 save block 可容納約 30+ 個 slot

### 單一 Slot 的內部 Offset（slot-relative）

| Offset | Size | 用途 |
|---|---|---|
| `+0x00..+0x06` | 7 | header（含 fresh-capture flag 等；`+0x01` 觀察為 `01 01` 剛捕獲，學技/戰鬥後清為 `00 00`）|
| `+0x07` | 1 | **lineage pool count**（疑似進化譜系或卡片繼承資料的個數，**不是 UI 顯示的已學技能**）|
| `+0x08..+0x1B` | 20 | **lineage pool**：10 entries × 2 bytes = `(digimon_id, byte1)`，未用 = `FF 00`<br>byte1 觀察值 1..9，疑似「層級 / 世代距離」|
| `+0x1C` | 1 | **active flag**（`01` = 此 slot 有資料，`00` = 空 slot）|
| `+0x1D` | 1 | **物種 ID**（決定這隻 Digimon 的本體；非技能 ID 表）|
| `+0x1E..+0x25` | 8 | **名字**（最多 7 字元 + `0xFF` 結尾，剩餘 `0x00` padding；編碼見 §5）|
| `+0x26..+0x3F` | 26 | stat block（HP/PP/ATK/DEF 等，部分對到，未細拆）|
| `+0x40..+0x41` | 2 | **EXP（LE16）** |
| **`+0x42`** | 1 | ⭐ **已學技能 count**（玩家在 UI 看到的數量，0..5）|
| **`+0x43..+0x47`** | 5 | ⭐ **已學技能列表**：最多 5 個，每個 1 byte 的技能 ID，剩餘 `0x00`<br>第 1 項（`+0x43`）= **主畫面顯示的當前形態** |

### 修改技能 — 你只需要動這 6 個 byte

要讓 Digimon 學會某些技能，**只動 `+0x42`（count）+ `+0x43..+0x47`（list）**，不要動 `+0x07/+0x08..` 池：

- `+0x42` = 你要他會幾個（0..5）
- `+0x43` = 第 1 個技能 ID（也是主畫面顯示的）
- `+0x44..+0x47` = 第 2..5 個技能 ID，沒用到的位置 `0x00`

### 重要規則

1. **沒有「鏡像」概念**。看起來像 mirror 的 `+0x97/+0x98` 是 slot 2（隔壁那隻 Digimon）— stride = `0x48`
2. `+0x07/+0x08..` 的 lineage pool 改了**不影響** UI 顯示的「已學技能」，但語意未確認，建議不要動
3. 上限 5（slot 內 list 區只 5 bytes）。沒驗過 `+0x42 > 5` 會發生什麼
4. 第 1 項 = 主畫面顯示的當前形態。建議放最強或玩家想顯示的那個
5. 兩個 save block (`$6000` 與 `$6B29`) 必須同步寫入

### 已學技能對應到「Slot 1」的絕對 Offset

實務上最常改的是 slot 1（玩家主夥伴 Veedramon），絕對位置：

| 絕對 offset（Block 0）| 用途 |
|---|---|
| `+0x064` | active flag |
| `+0x065` | 物種 ID（Veedramon = `0x4F`）|
| `+0x066..+0x06D` | 名字 |
| `+0x088..+0x089` | EXP LE16 |
| **`+0x08A`** | **已學 count** |
| **`+0x08B..+0x08F`** | **已學列表** |

Block 1 的對應位置 = 上述 + `0xB29`（例：`+0x08A` → `+0x6BB3`）。

---

## 7. Digimon / 技能 ID 表

ROM `$371349` 起的字串表，**索引 = 技能 ID**（從 0 起）：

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
| `0x49` | (Foxfire — 名稱表處理特殊，超出主表範圍) |

> ID `0x00..0x48` 在主名稱表內全可用、可顯示；`0x49+` 仍可寫入並讀取，但顯示異常（名稱表處理破損）。

### 已知物種 ID（slot `+0x1D`）

| 物種 ID | Digimon |
|---|---|
| `0x02` | Agumon（主角樁）|
| `0x4F` | Veedramon |

> 物種 ID 表跟技能 ID 表是**不同的編號系統**（範圍重疊但意義不同）。完整物種 ID 表待補。實際存檔中觀察到 `0x1A`、`0x27`、`0x2C` 等其它物種 ID，但對應的 Digimon 名稱未確認。

---

## 8. Python 工具（自含）

本倉庫內附的 [`add_omega_gold.py`](add_omega_gold.py) 即為下面這份完整可跑的工具，包含：

- 從 ROM 載入 CRC table
- 掃描存檔找指定物種（預設 Veedramon）的所有 slot
- 互動式選擇要修改哪一隻
- 自動加技能（夠空格直接 append；不夠就問你要覆蓋哪一個）
- 兩個 save block 同步寫入 + CRC 重算
- 寫回新檔

> 想直接執行請見 [README §使用 add_omega_gold.py](README.md#使用-add_omega_goldpy)；下方完整原始碼是同一份腳本的內嵌版本，可直接複製貼上。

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

> 重點 helper：`fix_save(data, tbl)` 在你做完任何 byte 改動後呼叫一次即可，會幫你算好兩個 block 的 CRC。

---

## 9. 常見修改範例

下面範例都假設你已經有 `data = bytearray(open(SRC,'rb').read())` 和 `tbl = load_crc_table(ROM_PATH)`。

### 9.1 替換 Slot 1（Veedramon 主夥伴）的唯一已學技能

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x01     # learn count = 1
    data[base + 0x8B] = 0x47     # 已學 = Omegamon（也是顯示形態）
    for i in range(1, 5):
        data[base + 0x8B + i] = 0x00
fixed = fix_save(bytes(data), tbl)
open(DST,'wb').write(fixed)
```

### 9.2 讓 Slot 1 的 Veedramon 同時學會 3 個技能

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x03
    data[base + 0x8B] = 0x47     # Omegamon（主畫面顯示）
    data[base + 0x8C] = 0x3C     # Puppetmon
    data[base + 0x8D] = 0x48     # Goldramon
    data[base + 0x8E] = 0x00
    data[base + 0x8F] = 0x00
fixed = fix_save(bytes(data), tbl)
open(DST,'wb').write(fixed)
```

### 9.3 改任意 Slot 的已學技能（通用公式）

任意 slot N（N ≥ 1）的絕對位置：

```python
SLOT_BASE = 0x048 + (N - 1) * 0x48     # block-relative

for base in (0x6000, 0x6B29):
    s = base + SLOT_BASE
    data[s + 0x42] = count             # 已學數量 0..5
    data[s + 0x43] = first_skill_id    # 第 1 個（也是顯示）
    data[s + 0x44] = second_skill_id
    # ... 最多 +0x47
```

### 9.4 找出存檔中所有指定物種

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

### 9.5 切換主畫面顯示形態（不改其它已學技能）

只要把 `+0x43`（slot 內的已學列表第 1 項）跟現有列表中某項對調即可：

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

## 10. 修改檢查清單

對任意 slot 改技能後逐項檢查：

- [ ] 你動的是 `slot+0x42`（count）和 `slot+0x43..+0x47`（list），不是 `slot+0x07/+0x08..` 池
- [ ] count 值等於 list 中 `0x00` 結尾前的有效 entry 數
- [ ] List 第 1 項（`slot+0x43`）= 你想在主畫面顯示的形態
- [ ] **Save Block 0** (`$6000`) 內的對應 byte 已更新
- [ ] **Save Block 1** (`$6B29`) 內的對應 byte 已**同步**更新（兩 block 必須一致）
- [ ] 呼叫 `fix_save(data, tbl)` 重算兩 block 的 CRC（big-endian 寫入）
- [ ] 三個 sentinel byte (`$4000`、`$4FC2`、`$7FFF`) 維持 = `0`
- [ ] 輸出檔大小 = 32768 bytes
- [ ] Magic byte 維持：每 block `+0x000` = `0x02`，`+0x003+len` = `0x03`

完成這些，模擬器與實機都會接受。

---

## 11. 部分解 / 未解項目

### 已解 ✅

- 字符編碼（大小寫不同偏移）
- Slot 結構（stride `0x48`，0..N 連續排列）與 UI 關鍵欄位
- **真正的「已學技能」欄位**：`slot+0x42` (count) + `slot+0x43..+0x47` (list, max 5)
- 技能 ID 表（73 個）
- 物種 ID 部分（`0x02`=Agumon、`0x4F`=Veedramon；`0x1A/0x27/0x2C` 等在玩家存檔中觀察到）
- CRC-16 演算法、起終點、儲存格式
- 修改技能 / 新增技能的完整流程（單 slot、多 slot）
- 雙 save block 同步寫入
- Sentinel byte 位置與檢查邏輯（黑箱實證）

### 部分解 ⚠️

- **lineage pool（`slot+0x07/+0x08..+0x1B`）的精確意義**：byte1 觀察值 1..9，可能是「進化譜系層級 / 卡片繼承距離」。改了不影響 UI 顯示，亦不會崩，但語意未確認
- **stat block** 部分欄位含義（EXP@`+0x40` LE16 已確認；cur HP/PP/VP 概略已對應，max 欄位、ATK/DEF/STR 還沒對到）
- **CRC table 與標準 poly 0x8911 推導不符**：可能 ROM 用了預先打散或非標準變體；目前繞道走「直接從 ROM 讀」

### 未解 ❓

- 完整物種 ID 表（73+ Digimon，只確認 2 個物種 ID 對應）
- lineage pool byte1 的精確語意
- Save block data 區內其它大量欄位（金錢、進度旗標、地圖位置、bestiary、DigiBeetle 設定…）
- Slot 0「Agumon + Biyomon」雙夥伴記錄的真實意義（推測為劇情主角固定夥伴）
- ID `0x49+` 的名稱表為何破損 / Foxfire 是不是真實技能
- BIOS 對三個 sentinel byte 的精確檢查邏輯（為什麼 ≠ 0 會拒讀）
- 已學列表上限是否真為 5（slot+0x43..+0x47 五 byte 槽位限制）
- 遊戲學習新技能時的「實際上限」（黑箱觀察 ≤ 5，但 patch 可寫到 5；超過未測）

---

## 12. 破解歷程

供後人參考的逆向過程簡述：

1. **Diff 比對** Agumon / Veedramon / Puppetmon 三個合法存檔 → 推出 slot 結構、技能槽佈局、字符編碼
2. **ROM 字串表搜尋** → 撈出 73 個 Digimon 名稱，索引 = 技能 ID
3. **直接 patch 失敗** → 確認有 checksum
4. **黑箱單 byte 測試（16 個檔）** → 確認 sentinel byte 與「per-bank 看似 fallback」現象
5. **算法暴力搜尋** → byte sum / XOR / 多種標準 CRC 全失敗 → 不是常見演算法
6. **Mesen debugger** 設斷點追 Load Save 流程：
   - `$D5B3D`（Start 入口）→ `$D57EC`（dispatcher）→ `$D5850`（驗算）→ `$D05F7`（CRC loop）→ `$D0623`（CRC step）
7. 從 `$D0623` 反推 CRC table 位置 → ROM 線性掃 → 找到 `0x3D0637` 的 256+256 byte 表
8. **逆推 polynomial = `0x8911`**，演算法自洽 → CRC 完全破解
9. **第一次 patch** 只改池 `+0x50` + 重算 CRC → 載入 OK 但顯示沒換 → 先以為漏改 `+0x8B`
10. **加 `+0x8B`** 後主畫面顯示變 Omegamon，**誤判為已成功**並寫進文件
11. **玩家回報**「實際只學到 1 個技能」→ 重新 diff 玩家正常存檔（多隻同名 Veedramon 不同學習狀態）→ 發現原本以為的「池+鏡像」其實是兩隻不同 Digimon → **真正的已學欄位在 `slot+0x42/+0x43..+0x47`**
12. 修正後再 patch → UI 顯示正確的多技能 → 完整破解

> 教訓：黑箱實證很容易在「主畫面顯示某技能」時誤以為「該 Digimon 學會該技能」。要驗證已學技能就要進**技能/形態列表**頁面看，不要只看主畫面顯示。

---

## 附錄 A：欄位速查卡

```
SRAM 32 KB
├─ $0000-$09FF     系統/BIOS
├─ $0A00-$3FFF     working memory（不必動）
├─ $4000           sentinel = 0  ⚠
├─ $4001-$4FBF     全域共享
├─ $4FC2           sentinel = 0  ⚠
├─ $4FC3-$5FFD     padding
├─ $6000-$6B26     Save Block 0    ← CRC 保護
│   ├─ +0x000      magic1 = 0x02
│   ├─ +0x001..2   length = 0x0B1F (LE16)
│   ├─ +0x003..    data
│   │   ├─ +0x000..+0x047   slot 0 (Agumon/Biyomon 主角樁)
│   │   ├─ +0x048..+0x08F   slot 1 ← Veedramon 預設位置
│   │   │   ├─ +0x07         lineage pool count（不是已學技能！）
│   │   │   ├─ +0x08..+0x1B  lineage pool 10×2 bytes
│   │   │   ├─ +0x1C         active flag (0x01)
│   │   │   ├─ +0x1D         物種 ID
│   │   │   ├─ +0x1E..+0x25  名字
│   │   │   ├─ +0x40..+0x41  EXP LE16
│   │   │   ├─ +0x42         ⭐ 已學技能 count (0..5)
│   │   │   └─ +0x43..+0x47  ⭐ 已學技能列表
│   │   └─ +0x090, +0x0D8, ...   slot 2, 3, ...（stride 0x48）
│   ├─ +0xB1F+1   magic2 = 0x03
│   └─ +0xB20..21 CRC-16 BE
├─ $6B29-$764D     Save Block 1（內容鏡像 Block 0）
├─ $764E-$7FFE     padding
└─ $7FFF           sentinel = 0  ⚠
```

---

文件版本：實證可重現，CRC 與多 slot patch 已通過模擬器驗證。歡迎 fork、改進、補完未解項目。
