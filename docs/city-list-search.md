# 多語言城市搜尋：設計與實作規格

> 目標專案：World Time Pal（Flutter，iOS + Android）
> 讀者：AI coding agent。請完全照本文件實作；標示 **DECISION** 的地方代表決策已定，不需再討論。

---

## 1. 目標

讓用戶可以用**任何支援的語言**輸入地名來新增城市到世界時鐘清單，並且以 **App 目前的介面語言**顯示城市名稱。

### 需求

1. 搜尋**不限於目前的 UI 語言**。輸入 `Tokyo`、`東京`、`とうきょう`、`도쿄`、`Токио` 都必須找到東京。
2. 搜尋也要能比對拼音／羅馬字、常見別名（`NYC`、`北平`）、以及 IANA 時區字串（`Asia/Shanghai`、`GMT+8`）。
3. 已儲存的城市只存穩定的 `city_id`。顯示名稱在畫面渲染時才查表，因此切換 UI 語言後，所有已儲存的城市會立即跟著更新。
4. 完全**離線**。在中階手機上，每次按鍵的搜尋結果需在約 50 ms 內顯示。
5. 顯示名稱的組合方式要符合各語言的慣例順序（見 §8）。

### 非目標

- 不使用線上 geocoding（不用 Google Places / MapKit）。
- 不支援街道級地址，只做城市級地點。
- 暫不支援用戶自訂城市名稱（日後再說）。

### 支援語言（初版）

`en`、`zh-Hant`、`zh-Hans`、`ja`、`ko`、`es`、`fr`、`de`、`pt`

此清單對應 App 目前支援的語言（中文含繁、簡兩種字形）。初版不支援俄文。日後新增語言時，應只需擴充資料建置設定並補上該語言測試，不需修改搜尋架構。

城市資料的語言設定集中放在 `tools/locales.json`，並與 App 的 ARB 語言資源清單保持一致。新增語言時，也要補上對應的城市資料測試與介面翻譯；搜尋正規化和查詢架構不需重寫。

---

## 2. 架構總覽

```
┌──────────────────────────┐   離線執行，由開發者／CI 觸發
│ tools/build_city_db.py   │
│  GeoNames + CLDR (Babel) │──► assets/city.db（SQLite，隨 App 打包）
│  + OpenCC t2s 對照表      │──► lib/search/t2s_table.dart（自動產生）
└──────────────────────────┘

┌──────────────────────────────── Flutter App ───────────────────────────────┐
│ CityRepository（drift / sqlite）◄── assets/city.db（首次啟動時複製）          │
│ TextNormalizer（必須與 Python 版本輸出逐字一致）                              │
│ CitySearchService.search(query, uiLocale) → List<CitySearchResult>         │
│ CityNameFormatter.format(city, uiLocale)  → String                         │
│ SavedCityStore（存 city_id + tz 備援）                                      │
│ SharedCityPicker（首頁與時間卡共用相同搜尋與介面）                            │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. 資料來源（皆為離線，且授權允許再散布）

| 來源 | 用途 | 授權 |
|---|---|---|
| GeoNames `cities15000.txt` | 城市本體資料（id、經緯度、時區、人口、國家、省份） | CC BY 4.0 |
| GeoNames `alternateNamesV2.txt` | 各語言名稱與別名 | CC BY 4.0 |
| GeoNames `admin1CodesASCII.txt` | 省／州代碼 → geonameid → 英文名稱 | CC BY 4.0 |
| GeoNames `countryInfo.txt` | 國家代碼清單 | CC BY 4.0 |
| Unicode CLDR（透過 Python `Babel`） | 各語言的國家名稱、**每個 IANA 時區在各語言的代表城市名** | Unicode License |
| OpenCC（`opencc-python-reimplemented` 或 `opencc`） | 產生繁體→簡體對照表 | Apache 2.0 |
| `pypinyin` | 中文名稱轉拼音 | MIT |
| `pykakasi` | 日文名稱轉平假名／羅馬字 | GPL-3（僅 build 時使用，**不隨 App 出貨**，只輸出資料） |

**授權標示：** 在 App 的「關於／授權」頁面加上「城市資料 © GeoNames (CC BY 4.0)、Unicode CLDR」。

建置腳本從 `https://download.geonames.org/export/dump/` 下載輸入檔到 `tools/cache/`（加入 .gitignore）。

---

## 4. SQLite Schema

檔案：`assets/city.db`。只由建置腳本產生，App 以**唯讀**方式開啟。

```sql
PRAGMA user_version = 1;

CREATE TABLE city (
  id          INTEGER PRIMARY KEY,      -- = GeoNames geonameid。資料更新時必須保持穩定。
  tz          TEXT    NOT NULL,         -- IANA 時區（canonical），例如 'Asia/Shanghai'
  country     TEXT    NOT NULL,         -- ISO 3166-1 alpha-2，例如 'CN'
  admin1      TEXT,                     -- GeoNames admin1 代碼，例如 '32'；組合 key = country || '.' || admin1
  lat         REAL    NOT NULL,
  lng         REAL    NOT NULL,
  population  INTEGER NOT NULL DEFAULT 0
);

-- 顯示名稱：每個（城市, 語言）一筆。缺的語言走 fallback（見 §8.3）。
CREATE TABLE city_name (
  city_id INTEGER NOT NULL,
  locale  TEXT    NOT NULL,             -- 'en'、'zh-Hant'、'zh-Hans'、'ja'...
  name    TEXT    NOT NULL,
  PRIMARY KEY (city_id, locale)
) WITHOUT ROWID;

CREATE TABLE admin1_name (
  key    TEXT NOT NULL,                 -- 'CN.32'
  locale TEXT NOT NULL,
  name   TEXT NOT NULL,
  PRIMARY KEY (key, locale)
) WITHOUT ROWID;

CREATE TABLE country_name (
  country TEXT NOT NULL,                -- 'CN'
  locale  TEXT NOT NULL,
  name    TEXT NOT NULL,
  PRIMARY KEY (country, locale)
) WITHOUT ROWID;

-- 搜尋索引：一個城市對應多個可搜尋字串。
CREATE TABLE search_alias (
  norm_text TEXT    NOT NULL,           -- normalize() 的輸出
  city_id   INTEGER NOT NULL,
  kind      INTEGER NOT NULL,           -- 0=官方名稱 1=別名 2=拼音／羅馬字／讀音 3=縮寫／IATA 4=時區字串
  locale    TEXT,                       -- 該字串來自的語言，不適用則為 NULL
  PRIMARY KEY (norm_text, city_id, kind)
) WITHOUT ROWID;
-- WITHOUT ROWID 且 PK 以 norm_text 開頭 => 前綴範圍查詢可直接使用 PK 的 b-tree。

-- 時區名稱一個時區只儲存一次，搜尋時再依 tz 展開成城市，避免重複資料。
CREATE TABLE timezone_alias (
  norm_text TEXT NOT NULL,
  tz        TEXT NOT NULL,
  locale    TEXT,
  PRIMARY KEY (norm_text, tz)
) WITHOUT ROWID;

-- 選用，僅第二階段（子字串搜尋）：見 §7.4
```

目標 DB 大小：含上述 9 個顯示 locale，未壓縮 ≤ 6 MB。若超過，可針對某個國家移除覆蓋率低於 30% 的語言之 `alternateNames`，但**絕不可移除 `en`**。

---

## 5. 建置腳本：`tools/build_city_db.py`

Python 3.11+。相依套件寫在 `tools/requirements.txt`：`babel`、`pypinyin`、`pykakasi`、`opencc-python-reimplemented`。

### 5.1 步驟

1. **載入城市並依下列收錄規則篩選**（三條規則的聯集；**DECISION**：不再加其他規則）。來源檔 `cities15000.txt`（Tab 分隔）。使用的欄位：`0 geonameid, 1 name, 2 asciiname, 3 alternatenames, 4 lat, 5 lng, 6 feature class, 7 feature code, 8 country, 10 admin1, 14 population, 17 timezone`。
   - **規則 A：人口。** `population >= 100000`。2026-12-18 GeoNames 資料產生 6,296 個城市；實際數量隨資料更新變動。
   - **規則 B：各國首都。** feature code 為 `PPLC`，每個國家都要有。若首都不在 `cities15000`（極小的首都，例如 Funafuti、Majuro），改從 `cities1000.txt` / `cities5000.txt` 讀取。
   - **規則 C：時區代表城市。** 對每一個 canonical IANA 時區，選同一時區內人口最多的 GeoNames 城市；若該時區沒有 GeoNames 城市，就提供可搜尋的純時區結果。2026-12-18 建置涵蓋 312 個 canonical 時區，其中 21 個是純時區結果。
   - **只使用 canonical 時區：** 用 `zoneinfo`／tzdata 的 `backward` 連結，把 `city.tz` 統一轉成 canonical IANA id（`Asia/Calcutta` → `Asia/Kolkata`、`Asia/Saigon` → `Asia/Ho_Chi_Minh` 等）。DB 內同一個時區不可出現兩種 id。
   - 2026-12-18 建置產生 6,434 個城市，SQLite 檔案大小 5,947,392 bytes（未壓縮，小於 6 MB）。建置結束時印出摘要（各規則收錄數、各國城市數、時區覆蓋狀況）。
2. **載入別名**：讀 `alternateNamesV2.txt`。欄位：`0 id, 1 geonameid, 2 isolanguage, 3 alternate name, 4 isPreferredName, 5 isShortName, 6 isColloquial, 7 isHistoric`。只保留 `geonameid` 在城市集合內的資料列。
3. **GeoNames 語言代碼對應 App 語言：**

   | GeoNames `isolanguage` | App locale |
   |---|---|
   | `en` | `en` |
   | `zh-TW`、`zh-HK`、`zh-Hant` | `zh-Hant` |
   | `zh-CN`、`zh-SG`、`zh-Hans` | `zh-Hans` |
   | `zh`（未指定） | 判斷字形：若含「繁體獨有字」（`t2s(c) != c` 的字）→ `zh-Hant`，否則 `zh-Hans` |
   | `ja`、`ko`、`es`、`fr`、`de`、`pt` | 同名 |
   | `ja-Latn`、`ja_rm`、`wuu`、`yue` 等 | **DECISION**：不用於顯示；可作為別名（kind=1） |
   | `abbr`、`iata`、`icao` | kind=3 別名，locale 為 NULL |
   | `link`、`post`、`wkdt`、`unlc`、`faac`、`fr_1793`、`tcid` | 忽略 |

4. **填入 `city_name`**
   - 每個（城市, 語言）：優先選 `isPreferredName=1`；否則選非歷史、非口語的資料，且 id 最小者；再不行取第一筆。
   - **補齊 zh-Hant / zh-Hans：** 若只有其中一種，用 OpenCC（`s2twp` / `t2s`）轉出另一種，不需額外標記。
   - 若某語言沒有名稱：**不要插入資料列**（執行階段走 fallback，見 §8.3）。
   - `en` 一律要有：使用 GeoNames 的 `name` 欄位。
5. **填入 `admin1_name`**：英文來自 `admin1CodesASCII.txt`，其他語言來自該 admin1 geonameid 的別名。**填入 `country_name`**：使用 Babel 的 `Locale(locale).territories[country]`。
6. **填入 `search_alias`**：對每個城市產生下列所有字串，各自經過 `normalize()`（§6），並以 `(norm_text, city_id, kind)` **去重**：
   - kind 0：每一筆 `city_name`。
   - kind 1：其他非歷史、屬於支援語言的別名，加上 `alternatenames` 欄位中以逗號分隔、非空且長度 ≤ 40 的項目，以及 `asciiname`。
   - kind 2：中文名稱 → 無聲調的完整拼音（`shanghai`）、拼音首字母（`sh`）；**注音不在範圍內**。日文名稱 → 平假名讀音與羅馬字（`tokyo`、`toukyou`、`tōkyō`→`tokyo`）。韓文名稱 → 不需額外處理（normalizer 的 Hangul 分解已支援注音式輸入）。
   - kind 3：IATA 代碼（`NYC`、`LON`），以及 `tools/aliases.yaml` 內人工維護的縮寫（`NYC`、`LA`、`SF`、`HK`、`北平`、`帝都`…）。
   - 時區索引：將每個時區的完整 IANA id、斜線後半段、各支援語言的代表城市名稱、UTC/GMT offset 和常見縮寫存入 `timezone_alias`。搜尋時依 `tz` 展開成城市結果，避免為同一時區的每個城市重複儲存別名。
7. **產生 `lib/search/t2s_table.dart`：** 一個 `const Map<int,int>`，內容為「碼位 → 碼位」，涵蓋所有 OpenCC `t2s(c) != c` 的單字（使用 `t2s` 設定）。Dart 版 normalizer 會用它。Python 版 normalizer 使用同一份對照表（建置時同步輸出 JSON），確保兩邊一致。
8. 執行 `VACUUM; ANALYZE;`，輸出 `assets/city.db` 和 `assets/city.db.sha256`。
9. 輸出 `tools/out/normalize_golden.json`（見 §6.3），供兩邊測試使用。

### 5.2 CLI

```
python tools/build_city_db.py --out assets/city.db --min-population 100000
```

腳本必須是**確定性的**（插入前排序、固定亂數種子），重複執行結果要完全相同。

---

## 6. 文字正規化

**一個函式、兩套實作（Python + Dart），輸出必須完全一致。** 建索引與每次查詢都使用它。

### 6.1 演算法 `normalize(s)`

依序執行：

1. Unicode **NFKD**（同時把全形轉半形，例如 `Ｔｏｋｙｏ` → `Tokyo`）。
2. 移除所有分類為 **Mn**（組合符號，即重音符號）的碼位。`São Paulo` → `Sao Paulo`。
3. **轉小寫**（Unicode simple lowercase；另外 `ß` → `ss`、`ı` → `i`）。
4. **片假名 → 平假名：** 碼位在 U+30A1..U+30F6 的減 0x60。（`トウキョウ` → `とうきょう`）。長音符 `ー`（U+30FC）保持不變。
5. 使用自動產生的 `t2s` 對照表做**繁體 → 簡體**（單字轉換）。（`東京`→`东京`、`紐約`→`纽约`）。注意：此步驟必須在 NFKD 之後。
6. 移除**所有**空白字元，以及 `-`、`'`、`’`、`.`、`,`、`_`、`/`、`(`、`)`。
7. 回傳結果。

備註：
- Hangul 音節在 NFKD 下會分解成 jamo。這是**可接受的**，且兩邊一致；這樣用戶輸入到一半的音節也能找到 `도쿄`。
- Dart 需要 NFKD 實作：使用 `unorm_dart`（或同等的純 Dart 套件），並固定版本。**不要**依賴 `intl` 的 normalizer。
- 正規化與語言無關，不可把 locale 傳進去。

### 6.2 介面

```dart
// lib/search/text_normalizer.dart
String normalize(String input);
```
```python
# tools/normalizer.py
def normalize(s: str) -> str: ...
```

### 6.3 Golden 測試（必要）

`tools/out/normalize_golden.json` 內容為 `[{"in": "...", "out": "..."}]`。Python（`pytest`）與 Dart（`flutter test`）都要載入並逐筆比對。最少案例：

| in | out |
|---|---|
| `Tokyo` | `tokyo` |
| `東京` | `东京` |
| `东京` | `东京` |
| `トウキョウ` | `とうきょう` |
| `São Paulo` | `saopaulo` |
| `Zürich` | `zurich` |
| `Ｎｅｗ　Ｙｏｒｋ` | `newyork` |
| `St. John's` | `stjohns` |
| `Xi'an` | `xian` |
| `ÅLESUND` | `alesund` |
| `Straße` | `strasse` |
| `UTC+8` | `utc+8` |
| `Asia/Shanghai` | `asiashanghai` |
| `도쿄` | NFKD 分解後的 jamo 序列（由參考實作產生） |

其餘案例由 Python 參考實作產生，Dart 測試必須完全吻合。

---

## 7. 搜尋

### 7.1 API

```dart
class CitySearchResult {
  final int cityId;
  final String tz;
  final String displayName;      // 依 §8 以 uiLocale 組合
  final String subtitle;         // 時區 id，例如 'Asia/Shanghai'（與目前 UI 相同）
  final int matchedKind;         // 供除錯／排序使用
}

abstract class CitySearchService {
  Future<List<CitySearchResult>> search(String query, Locale uiLocale, {int limit = 30});
}
```

### 7.2 查詢演算法

1. `q = normalize(query)`。若為空 → 回傳**預設清單**（§7.5）。
2. 使用**範圍查詢**做前綴比對（才能用到 PK 索引；**不要用 `LIKE`**）：

   ```sql
   SELECT city_id, kind, norm_text
   FROM search_alias
   WHERE norm_text >= :q AND norm_text < :q_upper   -- q_upper = q 的最後一個 code unit + 1
   LIMIT 500;
   ```
3. 同時對 `timezone_alias` 做前綴範圍查詢，再依 `tz` 展開成城市。依 `city_id` 分組，每個城市只保留分數最高的命中。
4. Join `city` 取得 `population`、`tz`、`country`、`admin1`。
5. 計分（越高越好），在 Dart 內計算：

   ```
   score = 1000 * (norm_text == q ? 1 : 0)                 // 完全相符
         +  200 * (kind == 0 ? 1 : 0)                      // 官方名稱
         +  100 * (kind == 1 ? 1 : 0)
         +   50 * (kind in (2,3) ? 1 : 0)
         +   10 * (kind == 4 ? 1 : 0)                      // 時區命中權重最低
         +   30 * (別名的 locale 與 uiLocale 的基礎語言相同 ? 1 : 0)
         +   20 * log10(population + 1)
         -    2 * (norm_text.length - q.length)            // 補完的字數越少越接近
   ```
6. 依分數遞減排序；同分時依 `population` 遞減，再依 `city_id` 遞增。取前 `limit` 筆。
7. 對最終清單套用 §8 的格式化（批次查詢 `city_name`、`admin1_name`、`country_name`，**不可 N+1 查詢**）。

所有入口必須呼叫同一個 `SharedCityPicker` UI 元件及 `CitySearchService`。首頁與時間卡可傳入不同標題與已加入城市集合，但不可各自維護搜尋、排序或結果列樣式。

### 7.3 Debounce 與並行

- Debounce 80 ms。取消／忽略過期的結果（使用單調遞增的 request id）。
- sqlite 查詢放在背景 isolate 執行（使用 drift 的 isolate 支援或 `compute`）。

### 7.4 第二階段（不在 MVP）：子字串比對

若之後有需求（例如輸入 `york` 要找到 `New York`），新增 FTS5 表，使用 `tokenize='trigram'` 對 `norm_text` 建索引，只在前綴搜尋結果少於 5 筆時啟用，並放在 feature flag 後面。

### 7.5 查詢為空時的預設清單

顯示：(1) **排除**用戶已加入的城市；(2) 符合裝置地區的國家中，人口前 20 名的城市；(3) 接著是全球人口排名。不要寫死，用 SQL 計算。

### 7.6 預期行為（驗收範例）

| 查詢（UI 語言） | 必須出現在前 3 名 |
|---|---|
| `tokyo`（zh-Hant） | Tokyo（東京） |
| `東京`（en） | Tokyo |
| `とうきょう`（任何語言） | Tokyo |
| `sh`（zh-Hant） | Shanghai（透過拼音首字母） |
| `shang`（en） | Shanghai |
| `paris`（en） | Paris（法國）**排在** Paris（德州）之前 |
| `nyc` | New York |
| `紐約` / `纽约` | New York |
| `asia/shanghai` | Shanghai（以及同時區的其他城市，依人口排序） |
| `gmt+8` | UTC+8 時區的城市，依人口排序 |
| `zurich` | Zürich |
| `springfield` | 多個 Springfield，各自帶有消歧義用的省份（§8.2） |

---

## 8. 顯示名稱

### 8.1 原則

絕不儲存預先串好的字串。儲存結構化的各個部分，在渲染時才組合。

### 8.2 組合規則

組成部分：`city`（城市）、`admin1`（省／州）、`country`（國家）。

- 預設格式 = **城市 + 國家**（例如 `Shanghai, China` / `中國上海`，順序見下表）。
- **只有在需要消歧義時**才加上 `admin1`：當同一個**搜尋結果清單或用戶已儲存清單**中，有另一個城市在同一國家且本地化城市名稱相同時。（在記憶體中對結果跑一輪簡單比對即可。）
- **依語言決定順序：**

  | 語言 | 順序 | 分隔符 | 範例（成都） |
  |---|---|---|---|
  | `en`、`es`、`fr`、`de`、`pt` | 城市、省份、國家（小 → 大） | `, ` | `Chengdu, Sichuan, China` |
  | `zh-Hant`、`zh-Hans`、`ja` | 國家、省份、城市（大 → 小），中文／日文**無分隔符** | （無） | `中國四川成都` / `中国四川成都` |
  | `ko` | 國家、省份、城市，以空白分隔 | ` ` | `중국 쓰촨성 청두` |

  此表請做成資料驅動，放在 `lib/search/name_format_rules.dart`，新增語言時不需修改邏輯。

- **清單列 UI：** 主行 = 格式化後的名稱；副行 = IANA 時區 id（維持目前的 UI 風格）。在主時鐘清單（非搜尋畫面）可以使用較短的形式（只顯示城市）；請實作 `CityNameFormatter.formatShort()`，只回傳本地化後的城市名稱。

### 8.3 各部分的 Fallback 順序

對語言 `L`，依序取第一個有資料的名稱：

| 要求的語言 | 順序 |
|---|---|
| `zh-Hant` | `zh-Hant` → `zh-Hans`（建置時已用 OpenCC 轉好，執行階段不轉換）→ `en` |
| `zh-Hans` | `zh-Hans` → `zh-Hant` → `en` |
| `pt`、`es`、`fr`、`de`、`ja`、`ko` | `L` → `en` |
| 任何語言 | 最後手段：GeoNames ascii 名稱（已存為 `en`） |

地區變體也要對應到基礎語言（`zh-TW`→`zh-Hant`、`zh-HK`→`zh-Hant`、`zh-CN`/`zh-SG`→`zh-Hans`、`pt-BR`→`pt`、`es-MX`→`es`）。請集中在一個函式 `LocaleResolver.toAppLocale(Locale)`。

---

## 9. 已儲存的城市

```dart
class SavedCity {
  final int cityId;       // 對應 city.id（穩定）
  final String tzId;      // IANA 備援；若 DB 更新後 cityId 不見了就用它
  final int sortOrder;
}
```

- 持久化方式沿用 App 目前使用的機制（SharedPreferences / Drift）。**不要**儲存顯示名稱。
- 渲染時：`CityRepository.getById(cityId)`；若查不到（未來的 DB 移除了該城市），fallback 為顯示 `tzId` 的城市部分（`Asia/Shanghai` 取 `Shanghai`），並使用 UI 語言對應的 CLDR 代表城市名稱。
- 時間計算使用 DB 中 `city.tz`（取最新資料）搭配 `timezone` 套件（IANA tzdata）。tzdata 的更新與城市 DB 分開維護。

---

## 10. Flutter 實作細節

- 套件：`drift` + `sqlite3_flutter_libs`（或 `sqflite`）、`path_provider`、`timezone`、`unorm_dart`。固定版本。
- **Asset 處理：** 首次啟動（或 `assets/city.db.sha256` 變更時），把 `assets/city.db` 複製到 App support 目錄，並以唯讀方式開啟。已套用的 hash 存在 preferences。
- 資料夾結構：

  ```
  lib/
    city/
      city_repository.dart
      city_name_formatter.dart
      locale_resolver.dart
      saved_city_store.dart
    search/
      text_normalizer.dart
      t2s_table.dart            # 自動產生，請勿手動編輯
      city_search_service.dart
      name_format_rules.dart
    ui/add_city/
    add_city_sheet.dart       # 首頁與時間卡共用的城市選擇面板
  tools/
    build_city_db.py
    normalizer.py
    aliases.yaml
    tz_abbr.yaml
    locales.json
    requirements.txt
  assets/
    city.db
    city.db.sha256
  test/
    text_normalizer_test.dart
    city_search_service_test.dart
    city_name_formatter_test.dart
  ```
- 搜尋 UI 維持現有外觀：帶有 `+` 圖示的輸入框、placeholder `Place or timezone`（需做在地化）、清單列顯示名稱 + 時區 id + 右側的當地目前時間。
- `Locale` 改變時要重建清單列（監聽 `PlatformDispatcher.onLocaleChanged` 或 App 的 locale provider）。
- 無障礙：每一列的語意標籤 = 顯示名稱 + 目前時間。

---

## 11. 測試

### Python（`pytest`）
- `normalize` golden 測試（§6.3）。
- 建置腳本 smoke test：使用 200 筆 GeoNames 資料的 fixture，驗證資料列數量、`en` 名稱不可為空、PK 不可重複。
- 驗證每個 `city.tz` 都是有效的 IANA 時區（使用 `zoneinfo`）。
- 驗證每個 canonical 時區至少有一個城市（規則 C）。

### Dart（`flutter test`）
- `normalize` golden 測試（同一份檔案）。
- `CitySearchService` 測試：使用小型 fixture DB（`test/fixtures/city_small.db`），涵蓋 §7.6 每一列。
- `CityNameFormatter` 測試：涵蓋 §8.2 每種語言，包含消歧義與 fallback 順序。
- 效能測試：在完整 DB 上跑 1000 次隨機前綴查詢，CI 模擬器等級硬體下 p95 < 50 ms（只記錄，不讓 build 失敗）。

---

## 12. 驗收標準（完成的定義）

1. §7.6 的所有範例皆通過。
2. 更改 App 語言後，所有已儲存城市的名稱立即更新，不需重新新增。
3. Python 與 Dart 的 normalizer golden 測試皆通過。
4. DB ≤ 6 MB；包含依收錄規則挑選的城市及所有 canonical 時區；建置腳本可重現。
5. 新增城市流程中沒有任何網路請求。
6. 授權／關於頁面可看到 GeoNames 與 CLDR 的標示。
7. 首頁和時間卡使用同一個選擇器元件，搜尋和清單外觀一致。
8. GitHub Pages 的資料 feed workflow 建置、版本化、計算雜湊並發布城市資料庫；App 使用既有更新檢查下載及驗證新資料庫。城市資料庫與時區資料分開更新。

---

## 13. 建議實作順序

1. `tools/normalizer.py` + `normalize` golden 檔 → Dart 的 `text_normalizer.dart` + 測試。
2. `tools/build_city_db.py`（先只做 en）、schema、`CityRepository`。
3. 含排序的 `CitySearchService`；接上現有的新增城市面板。
4. 加入其他語言 + `city_name`／`admin1_name`／`country_name` + `CityNameFormatter` + fallback。
5. 拼音／羅馬字／時區別名。
6. 已儲存城市的資料模型變更。
7. 效能調整、授權頁面、收尾清理。

---

## 14. 待決問題（agent 不需等待回覆，請直接採用預設值）

- 是否加入繁體中文注音搜尋？**預設：不做**，日後再評估。
- 是否支援子字串搜尋？**預設：不做**（§7.4 第二階段）。
- 是否收錄人口低於 10 萬的城市？**預設：不收**，但各國首都與時區代表城市除外（規則 B、C）。熱門的小地點（例如度假小鎮）上線後依用戶回饋，再用 `tools/aliases.yaml` 之類的方式人工補充。
