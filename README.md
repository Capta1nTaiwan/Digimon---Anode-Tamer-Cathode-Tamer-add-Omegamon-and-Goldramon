# Digimon: Anode Tamer & Cathode Tamer (Veedramon Version, HK Color)
## Save File Reverse Engineering / 存檔格式逆向研究

A complete reverse-engineering of the save file format for the WonderSwan Color game **Digimon: Anode Tamer & Cathode Tamer — Veedramon Version (Hong Kong)**, including the slot layout, CRC-16 protection algorithm, character encoding, and a self-contained Python toolkit for modifying learned skills.

完整逆向 WonderSwan Color 遊戲《Digimon: Anode Tamer & Cathode Tamer — Veedramon Version (Hong Kong)》存檔格式，包含 slot 結構、CRC-16 保護演算法、字符編碼，以及自含的 Python 修改工具。

> 🇬🇧 [English](#english) ・ 🇹🇼 [中文](#中文)

---

## English

### What this is

A working, empirically reproducible answer to the question: *"How do I edit a Veedramon Version save?"*

Specifically, you can:
- Add evolution forms / skills to your Veedramon (e.g., Omegamon, Goldramon, Puppetmon)
- Patch any Digimon in any slot of the save
- Understand the SRAM layout and CRC protection well enough to write your own tools

Everything has been verified on emulator. CRC matches and saves load cleanly.

### Highlights

| Topic | Status |
|---|---|
| Slot layout (stride `0x48`, all UI-relevant fields) | Solved |
| **Learned-skill list location** (`slot+0x42` count + `slot+0x43..+0x47` list, max 5) | Solved |
| CRC-16 algorithm (poly `0x8911`, big-endian, ROM table at `0x3D0637`) | Solved |
| Character encoding (different offsets for upper/lower case) | Solved |
| Skill ID table (73 Digimon) | Solved |
| Species ID table | Partial (2/73 confirmed) |
| Stat block, money, progress flags, bestiary | Open |

### Quick Start

You need:
- Your own legal **dump of the original 4 MB ROM** — specifically the **Veedramon Version (Hong Kong)** release for **WonderSwan Color**, *not* the original black-and-white WonderSwan release. The CRC lookup table this project relies on lives at ROM offset `0x3D0637` and only matches this HK Color cartridge.
- Your **save file** (`.sav`, exactly 32768 bytes)
- **Python 3.8+**

Three lines to make Veedramon learn Omegamon + Goldramon (slot 1, the default partner):

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x03                       # learn count
    data[base + 0x8B:base + 0x90] = bytes((0x47, 0x3C, 0x48, 0, 0))  # Omega, Puppet, Gold
fixed = fix_save(bytes(data), tbl)                 # recompute CRCs
```

For the full picture (where `tbl` comes from, how `fix_save` works, the full interactive patcher), see the detailed docs.

### Files in this repo

| File | Purpose |
|---|---|
| [`README.md`](README.md) | This file — overview, quick start, and links |
| [`Digimon_Veedramon_SaveFormat_EN.md`](Digimon_Veedramon_SaveFormat_EN.md) | **Full English guide** — SRAM map, CRC algorithm, slot layout, ID tables, full Python toolkit, recipes |
| [`Digimon_Veedramon_SaveFormat.md`](Digimon_Veedramon_SaveFormat.md) | **Full Chinese guide / 完整中文指南** — same content as the English version |
| [`add_omega_gold.py`](add_omega_gold.py) | The main interactive tool. Scans a save, finds every Veedramon, and adds Omegamon + Goldramon to its learned-skill list (asks you which existing skill to overwrite if there's no room) |
| `Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).sav` | A reference save used as the default input by `add_omega_gold.py` so you can run the tool out-of-the-box |

> The full Python toolkit is also embedded inside both `SaveFormat` docs as a single copy-paste-and-run script.

### Using `add_omega_gold.py`

The script scans your save for every Veedramon (species `0x4F`), prints each one's current learned-skill list, and adds Omegamon (`0x47`) + Goldramon (`0x48`) to whichever you choose.

**Setup**

1. Bring your own legal **ROM dump** (`.wsc`, 4 MB). It **must be the Veedramon Version (Hong Kong) release for WonderSwan Color** — *not* the original WonderSwan B&W version. The script reads CRC table data at fixed ROM offsets that only match this specific cartridge.
2. Open `add_omega_gold.py` and edit `ROM_PATH` to point at it:
   ```python
   ROM_PATH = r'C:\path\to\Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc'
   ```
3. By default `SRC` is the bundled reference save in this folder, and `DST` writes to `output.sav` next to the script. Override if you want to patch your own save:
   ```python
   SRC = r'C:\path\to\your_save.sav'
   DST = r'C:\path\to\where_to_write.sav'
   ```

**Run**

```bash
cd "Digimon - Anode Tamer & Cathode Tamer"
python add_omega_gold.py
```

**Behavior per Veedramon found**

| Situation | What the script does |
|---|---|
| Already knows both Omegamon and Goldramon | Skip silently |
| Has 2+ free slots | Append both, no prompts |
| Has 1 free slot, missing 2 skills | Append 1, ask you which existing skill to overwrite for the other |
| Has 0 free slots | Ask you which existing skills to overwrite |

You can target a specific Veedramon by number (e.g. `0`), multiple by space-separated numbers (e.g. `0 2`), or `all`. Empty input aborts.

**Sample run on the bundled reference save**

The bundled save contains a Veedramon named "Zeromaru" who already knows Omegamon + Goldramon, so the script reports nothing to do — confirming the toolchain works:

```
Found 1 Veedramon(s):

  [0] @block+0x318  name="Zeromaru"  learned (2/5): Omegamon, Goldramon

Patch which? (number, "all", or empty to abort): all

--- [0] @block+0x318 "Zeromaru" ---
  current (2/5): Omegamon, Goldramon
  already knows Omegamon AND Goldramon, skip.

Nothing to write.
```

To actually see a write, point `SRC` at a save where some Veedramon doesn't yet know one or both target skills.

**Targeting different skills or a different species**

Two configuration knobs at the top of the script:

```python
SKILLS_TO_ADD = (0x47, 0x48)   # Omegamon, Goldramon — change to any IDs from the ID table
TARGET_SPECIES = 0x4F          # Veedramon — change to scan a different species
```

Skill IDs are listed in [`Digimon_Veedramon_SaveFormat_EN.md` §7](Digimon_Veedramon_SaveFormat_EN.md#7-digimon--skill-id-table). You can pass 1–5 IDs in `SKILLS_TO_ADD`; the script will fit them in or ask you to overwrite as needed.

### Status & Limitations

What we cracked is enough to safely modify any Digimon's learned skills. Not yet cracked:
- Full species ID mapping (only Agumon and Veedramon confirmed)
- Stat block ATK/DEF/STR/MAX-HP fields
- Money, story progress flags, bestiary, DigiBeetle config
- The lineage pool at `slot+0x07/+0x08..` — values 1..9 in `byte1` suggest "evolution-lineage level", but unconfirmed

### A Hard-Won Lesson

The most useful thing in this repo isn't any single offset — it's a methodology lesson. Black-box experiments easily fool you: when changing one field made the main screen show a new Digimon name, we wrote down "feature X is solved." Wrong. The main screen shows only the *displayed form* (one byte). The real *learned skills list* lives elsewhere. The doc was wrong for several iterations until a player reported "in-game it only shows 1 skill learned" — re-diffing real saves revealed the actual structure.

When in doubt, **diff multiple real player saves with different states**, not just patch-and-eyeball.

### Contributing

Open questions are listed in the detailed docs (§11). Particularly wanted:
- Species ID ↔ Digimon mappings beyond Agumon/Veedramon
- Stat block field meanings (compare slots before/after stat changes)
- Whether the learned-list cap really is 5

Pull requests, save dumps with documented states, or new findings are all welcome.

### License

This is reverse-engineering documentation and patching tooling. **The ROM is not included** — you must bring your own legal dump. A user-generated reference `.sav` is bundled purely so the toolkit is runnable out-of-the-box. The code and documentation in this repo are released under MIT.

---

## 中文

### 這是什麼

對「**怎麼改 Veedramon 版存檔？**」這個問題的完整、可重現的答案。

具體可以做到：
- 為 Veedramon 加進化形態 / 技能（例如 Omegamon、Goldramon、Puppetmon）
- 修改存檔中任意 slot 的任意 Digimon
- 理解 SRAM 配置與 CRC 保護到能自己寫工具的程度

所有內容都經過模擬器實證，CRC 對得上、存檔可正常載入。

### 重點摘要

| 項目 | 狀態 |
|---|---|
| Slot 結構（stride `0x48`、所有 UI 相關欄位）| 已解 |
| **已學技能欄位位置**（`slot+0x42` count + `slot+0x43..+0x47` list，上限 5）| 已解 |
| CRC-16 演算法（poly `0x8911`、big-endian、ROM table 在 `0x3D0637`）| 已解 |
| 字符編碼（大小寫使用不同偏移）| 已解 |
| 技能 ID 表（73 個 Digimon）| 已解 |
| 物種 ID 表 | 部分（73 中確認 2 個）|
| Stat block、金錢、進度旗標、bestiary | 未解 |

### 快速開始

你需要準備：
- 自備合法的 **4 MB 原版 ROM dump** — 必須是 **Veedramon Version (Hong Kong) 的 WonderSwan Color（彩色機）版本**，**不是** WonderSwan 黑白機版本。本專案依賴的 CRC lookup table 位於 ROM `0x3D0637`，只與這個 HK Color 版相符。
- 你的 **存檔檔**（`.sav`，必須剛好 32768 bytes）
- **Python 3.8+**

讓 Veedramon 同時學會 Omegamon + Goldramon 的關鍵三行（slot 1，預設主夥伴位置）：

```python
for base in (0x6000, 0x6B29):
    data[base + 0x8A] = 0x03                       # 已學數量
    data[base + 0x8B:base + 0x90] = bytes((0x47, 0x3C, 0x48, 0, 0))  # Omega, Puppet, Gold
fixed = fix_save(bytes(data), tbl)                 # 重算 CRC
```

`tbl` 怎麼來、`fix_save` 怎麼做、完整互動式工具長怎樣 — 請看詳細文件。

### 倉庫檔案

| 檔案 | 用途 |
|---|---|
| [`README.md`](README.md) | 本檔 — 總覽、快速開始、連結 |
| [`Digimon_Veedramon_SaveFormat.md`](Digimon_Veedramon_SaveFormat.md) | **完整中文指南** — SRAM 配置、CRC 演算法、Slot Layout、ID 表、Python 工具、修改範例 |
| [`Digimon_Veedramon_SaveFormat_EN.md`](Digimon_Veedramon_SaveFormat_EN.md) | **Full English guide** — 內容與中文版完全對應 |
| [`add_omega_gold.py`](add_omega_gold.py) | 主要互動式工具：掃描存檔、找出所有 Veedramon、把 Omegamon + Goldramon 加入已學技能列表（不夠空格時會問你要覆蓋哪個現有技能）|
| `Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).sav` | 參考存檔，作為 `add_omega_gold.py` 的預設輸入，讓你能直接跑起來測試 |

> 完整 Python 工具也以可複製貼上的單檔形式內嵌在兩份 `SaveFormat` 文件裡。

### 使用 `add_omega_gold.py`

腳本會掃描存檔內所有 Veedramon（物種 ID `0x4F`），列出每一隻當前已學的技能，然後把 Omegamon (`0x47`) + Goldramon (`0x48`) 加進你選定的那幾隻。

**設定**

1. 自備合法的 **ROM dump**（`.wsc`，4 MB）— 必須是 **Veedramon Version (Hong Kong) 的 WonderSwan Color（彩色機）版本**，**不是** WonderSwan 黑白機版本。腳本讀取的 CRC table 位置寫死在這個版本特定的 ROM 偏移上。
2. 打開 `add_omega_gold.py`，把 `ROM_PATH` 改成你 ROM 的位置：
   ```python
   ROM_PATH = r'C:\path\to\Digimon - Anode Tamer & Cathode Tamer - Veedramon Version (Hong Kong).wsc'
   ```
3. 預設 `SRC` 是本資料夾附的參考存檔、`DST` 會輸出到同資料夾的 `output.sav`。要改用自己的存檔就覆寫：
   ```python
   SRC = r'C:\path\to\your_save.sav'
   DST = r'C:\path\to\where_to_write.sav'
   ```

**執行**

```bash
cd "Digimon - Anode Tamer & Cathode Tamer"
python add_omega_gold.py
```

**對每隻 Veedramon 的處理邏輯**

| 情境 | 腳本行為 |
|---|---|
| 已會 Omegamon 與 Goldramon | 自動跳過 |
| 至少 2 個空格 | 直接 append 兩個，不問 |
| 只有 1 個空格、缺 2 個技能 | append 1 個、問你要覆蓋哪個現有技能放另一個 |
| 沒空格 | 問你要覆蓋哪些現有技能 |

選擇對象：輸入單一編號（例如 `0`）、多個（用空白分隔，例如 `0 2`）、或 `all`。空白輸入則放棄。

**用附帶的參考存檔跑一次**

附帶的 `.sav` 內已有一隻名為「Zeromaru」的 Veedramon，**已經學會** Omegamon + Goldramon，所以腳本會回報「已會 ... 跳過」，藉此確認整套工具鏈能正確運作：

```
Found 1 Veedramon(s):

  [0] @block+0x318  name="Zeromaru"  learned (2/5): Omegamon, Goldramon

Patch which? (number, "all", or empty to abort): all

--- [0] @block+0x318 "Zeromaru" ---
  current (2/5): Omegamon, Goldramon
  already knows Omegamon AND Goldramon, skip.

Nothing to write.
```

要實際看到寫入動作，把 `SRC` 換成某隻 Veedramon 還沒學會這兩個技能的存檔即可。

**改成其它技能或其它物種**

腳本最上方有兩個可調項：

```python
SKILLS_TO_ADD = (0x47, 0x48)   # Omegamon, Goldramon — 可改成 ID 表中任意值
TARGET_SPECIES = 0x4F          # Veedramon — 改成其它物種 ID 即可掃描別隻
```

技能 ID 表見 [`Digimon_Veedramon_SaveFormat.md` §7](Digimon_Veedramon_SaveFormat.md#7-digimon--技能-id-表)。`SKILLS_TO_ADD` 可放 1~5 個 ID；腳本會自動判斷能不能裝下，裝不下就問你要覆蓋哪個現有技能。

### 狀態與限制

目前已破解的部分足以安全修改任意 Digimon 的已學技能。**尚未破解**：
- 完整物種 ID 對應（僅確認 Agumon 與 Veedramon）
- Stat block 中的 ATK/DEF/STR/MAX-HP 欄位
- 金錢、劇情進度旗標、圖鑑、DigiBeetle 設定
- `slot+0x07/+0x08..` 的 lineage pool — `byte1` 觀察到 1..9，疑似「進化譜系層級」但未確認

### 一個慘痛教訓

這個倉庫最有用的東西不是某個 offset，而是一個**方法論教訓**。黑箱實驗很容易騙到你：當改某個欄位讓主畫面顯示新 Digimon 名字時，我們以為「破解完成」。錯。主畫面只顯示「當前形態」（1 個 byte），**真正的已學技能列表在別處**。文件錯了好幾版，直到玩家回報「遊戲裡顯示只學會 1 個技能」，重新 diff 真實存檔才看到正確的結構。

不確定時，**diff 多份不同狀態的真實玩家存檔**，不要只 patch 一下用肉眼看。

### 貢獻

文件 §11 列出了所有未解項目。特別歡迎：
- Agumon/Veedramon 以外的物種 ID 對應
- Stat block 欄位的真實意義（比較改 stat 前後的 slot 差異）
- 確認已學技能上限是否真為 5

歡迎 PR、附詳細狀態說明的存檔 dump、或新發現。

### License

本倉庫是逆向研究文件與 patch 工具。**ROM 不附帶**，請自備合法副本；倉庫內附的參考 `.sav` 是玩家自製存檔，只是為了讓工具能 out-of-the-box 跑起來。本倉庫的程式碼與文件採用 MIT 授權。

---

## Acknowledgments

- The WonderSwan emulator community for accessible debugger tooling (Mesen)
- Bandai for the original game

## References

- Detailed reverse-engineering doc (English): [`Digimon_Veedramon_SaveFormat_EN.md`](Digimon_Veedramon_SaveFormat_EN.md)
- 詳細逆向研究文件（中文）：[`Digimon_Veedramon_SaveFormat.md`](Digimon_Veedramon_SaveFormat.md)
