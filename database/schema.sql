-- ============================================================================
-- 豪華訂房系統 V3.0（Option A）：7 個強實體集、8 張正規化關聯表（3NF/BCNF）。
-- 相容版本：PostgreSQL 17（含 Azure Database for PostgreSQL）。
-- 變更重點：
--   1. 移除無真實金流與員工權限之 payments 表，改採「現場付款預約制（Pay-at-Hotel）」。
--   2. 新增實體 amenities 與多對多橋接表 room_type_amenities，消除設施多值屬性並提供 AI 語意知識。
--   3. 新增實體 room_schedules 取代寫死之 rooms.current_status，支援日期區間清潔／維修排程。
--   4. 擴充 room_types 規格欄位（坪數、床型、樓層、窗戶景觀、採光說明、詳細介紹）。
-- ============================================================================
-- 這裡把整批建表包在同一個交易裡，途中出錯就不要只留下半套資料表。
BEGIN;

-- 1. 房型（Room Types）
-- 建立資料表：room_types。
CREATE TABLE room_types (
    -- IDENTITY 會自動產生 ID；PRIMARY KEY 讓每一筆房型都有自己的唯一編號。
    type_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 定義 房型名稱 欄位，型別為 TEXT，不可留空。
    type_name TEXT NOT NULL,
    -- 定義 描述 欄位，型別為 TEXT。
    description TEXT,
    -- 金額使用 NUMERIC 保留精確小數，避免浮點數造成金額誤差。
    base_price NUMERIC(12, 2) NOT NULL,
    -- 定義 可容納人數 欄位，型別為 INTEGER，不可留空。
    capacity INTEGER NOT NULL,
    -- 以下是房型的詳細規格，也是網站房型介紹與 AI 推薦會用到的資料。
    area_sqm INTEGER NOT NULL DEFAULT 25,
    -- 定義 床型配置 欄位，型別為 TEXT，不可留空，未指定時採用預設值。
    bed_config TEXT NOT NULL DEFAULT '標準雙人床',
    -- 定義 樓層範圍 欄位，型別為 TEXT，不可留空，未指定時採用預設值。
    floor_range TEXT NOT NULL DEFAULT '2F–6F',
    -- 定義 窗戶與景觀 欄位，型別為 TEXT，不可留空，未指定時採用預設值。
    window_view TEXT NOT NULL DEFAULT '市景對外窗',
    -- 定義 採光說明 欄位，型別為 TEXT，不可留空，未指定時採用預設值。
    lighting_note TEXT NOT NULL DEFAULT '自然採光良好',
    -- 定義 詳細介紹 欄位，型別為 TEXT。
    detailed_intro TEXT,
    -- CHECK 直接在資料庫把不合理的價格、人數與坪數擋掉。
    CONSTRAINT room_types_price_valid CHECK (base_price >= 0 AND base_price <> 'NaN'::numeric),
    -- 定義資料完整性限制：CONSTRAINT room_types_capacity_positive CHECK (capacity > 0),。
    CONSTRAINT room_types_capacity_positive CHECK (capacity > 0),
    -- 定義資料完整性限制：CONSTRAINT room_types_area_positive CHECK (area_sqm > 0)。
    CONSTRAINT room_types_area_positive CHECK (area_sqm > 0)
);

-- 2. 房型設施字典（Amenities，解決 1NF 多值屬性並支援語意檢索）
-- 建立資料表：amenities。
CREATE TABLE amenities (
    -- 設施單獨建表，同一種設施就不需要在不同房型重複存描述。
    amenity_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 定義 名稱 欄位，型別為 TEXT，不可留空，值不能重複。
    name TEXT NOT NULL UNIQUE,
    -- 定義 分類 欄位，型別為 TEXT，不可留空。
    category TEXT NOT NULL,
    -- 定義 描述 欄位，型別為 TEXT。
    description TEXT
);

-- 3. 房型與設施多對多關聯表（M:N Bridge Table，複合主鍵）
-- 建立資料表：room_type_amenities。
CREATE TABLE room_type_amenities (
    -- 兩個欄位都是外鍵；房型或設施被刪除時，對應的關聯紀錄也會一起刪除。
    type_id INTEGER NOT NULL REFERENCES room_types (type_id) ON DELETE CASCADE,
    -- 定義 設施 ID 欄位，型別為 INTEGER，不可留空，使用外鍵連到其他資料表。
    amenity_id INTEGER NOT NULL REFERENCES amenities (amenity_id) ON DELETE CASCADE,
    -- 複合主鍵防止同一房型重複加入同一個設施。
    PRIMARY KEY (type_id, amenity_id)
);

-- 4. 實體客房（Rooms，併發鎖根；清潔／維修已移至 room_schedules）
-- 建立資料表：rooms。
CREATE TABLE rooms (
    -- 定義 房間 ID 欄位，型別為 INTEGER，作為主鍵唯一辨識資料，編號由資料庫自動產生。
    room_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 房號不能重複；type_id 用來找出這間實體客房屬於哪個房型。
    room_number TEXT NOT NULL UNIQUE,
    -- 定義 房型 ID 欄位，型別為 INTEGER，不可留空，使用外鍵連到其他資料表。
    type_id INTEGER NOT NULL REFERENCES room_types (type_id),
    -- is_active 只表示房間是否啟用，不代表某個日期一定有空房。
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 5. 房務排程（Room Schedules：半開區間 [start_date, end_date) 清潔／維修）
-- 建立資料表：room_schedules。
CREATE TABLE room_schedules (
    -- 定義 排程 ID 欄位，型別為 INTEGER，作為主鍵唯一辨識資料，編號由資料庫自動產生。
    schedule_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 房務排程綁定實際房間，所以同房型的其他房間不會一起被封鎖。
    room_id INTEGER NOT NULL REFERENCES rooms (room_id),
    -- 定義 房務排程類型 欄位，型別為 TEXT，不可留空。
    block_type TEXT NOT NULL,
    -- 定義 排程起始日 欄位，型別為 DATE，不可留空。
    start_date DATE NOT NULL,
    -- 定義 排程結束日 欄位，型別為 DATE，不可留空。
    end_date DATE NOT NULL,
    -- 定義 原因 欄位，型別為 TEXT。
    reason TEXT,
    -- 定義 建立時間 欄位，型別為 TIMESTAMPTZ，不可留空，未指定時採用預設值。
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 限制排程只能是清潔或維修，且結束日必須晚於開始日。
    CONSTRAINT room_schedules_type_valid CHECK (block_type IN ('Cleaning', 'Maintenance')),
    -- 既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
    CONSTRAINT room_schedules_dates_valid CHECK (end_date > start_date)
);

-- 6. 房客（Guests）
-- 建立資料表：guests。
CREATE TABLE guests (
    -- guest_id 是系統內部用來關聯訂單的編號，不需要使用真實證件號碼當主鍵。
    guest_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 定義 名字 欄位，型別為 TEXT，不可留空。
    first_name TEXT NOT NULL,
    -- 定義 姓氏 欄位，型別為 TEXT，不可留空。
    last_name TEXT NOT NULL,
    -- 定義 電子郵件 欄位，型別為 TEXT，不可留空。
    email TEXT NOT NULL,
    -- 定義 電話 欄位，型別為 TEXT，不可留空。
    phone TEXT NOT NULL,
    -- 證件號碼另外保留給身分識別用途，目前這個欄位允許不填。
    identification_number TEXT
);

-- 7. 訂房（Reservations：現場付款預約制，預設 Confirmed，支援入住前隨時取消）
-- 建立資料表：reservations。
CREATE TABLE reservations (
    -- 定義 訂單 ID 欄位，型別為 INTEGER，作為主鍵唯一辨識資料，編號由資料庫自動產生。
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 用兩個外鍵把「誰訂房」和「訂哪間房」串起來。
    guest_id INTEGER NOT NULL REFERENCES guests (guest_id),
    -- 定義 房間 ID 欄位，型別為 INTEGER，不可留空，使用外鍵連到其他資料表。
    room_id INTEGER NOT NULL REFERENCES rooms (room_id),
    -- 入住日包含在住宿區間內，退房日不包含；同一天退房後仍可接下一組客人。
    check_in_date DATE NOT NULL,
    -- 定義 退房日 欄位，型別為 DATE，不可留空。
    check_out_date DATE NOT NULL,
    -- 記錄訂單成立時的總價，不必依日後變動的房型價格重算舊訂單。
    total_price NUMERIC(12, 2) NOT NULL,
    -- 現場付款預約制預設為 Confirmed；訂單狀態與房間是否啟用是兩回事。
    status TEXT NOT NULL DEFAULT 'Confirmed',
    -- 定義 入住人數 欄位，型別為 INTEGER，不可留空，未指定時採用預設值。
    guest_count INTEGER NOT NULL DEFAULT 1,
    -- 分開記錄訂單建立、更新與取消的時間，方便之後查詢紀錄。
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 定義 更新時間 欄位，型別為 TIMESTAMPTZ，不可留空，未指定時採用預設值。
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 定義 取消時間 欄位，型別為 TIMESTAMPTZ。
    cancelled_at TIMESTAMPTZ,
    -- 日期、金額、人數與狀態都在資料庫做基本檢查。
    CONSTRAINT reservations_dates_valid CHECK (check_out_date > check_in_date),
    -- 定義資料完整性限制：CONSTRAINT reservations_price_valid CHECK (total_price >= 0 AND total_price…。
    CONSTRAINT reservations_price_valid CHECK (total_price >= 0 AND total_price <> 'NaN'::numeric),
    -- 定義資料完整性限制：CONSTRAINT reservations_guest_count_positive CHECK (guest_count > 0),。
    CONSTRAINT reservations_guest_count_positive CHECK (guest_count > 0),
    -- 定義資料完整性限制：CONSTRAINT reservations_status_valid CHECK (status IN ('Pending', 'Confirme…。
    CONSTRAINT reservations_status_valid CHECK (status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled'))
);

-- 8. 住宿評價（Reviews：每筆訂單最多一則，1:0..1）
-- 建立資料表：reviews。
CREATE TABLE reviews (
    -- 定義 評價 ID 欄位，型別為 INTEGER，作為主鍵唯一辨識資料，編號由資料庫自動產生。
    review_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- UNIQUE 加在 reservation_id 上，限制一筆訂單最多只能留一則評價。
    reservation_id INTEGER NOT NULL UNIQUE REFERENCES reservations (reservation_id),
    -- 定義 星級評分 欄位，型別為 SMALLINT，不可留空。
    rating SMALLINT NOT NULL,
    -- 定義 留言 欄位，型別為 TEXT。
    comment TEXT,
    -- 定義 建立時間 欄位，型別為 TIMESTAMPTZ，不可留空，未指定時採用預設值。
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 評分只能是 1 到 5 星。
    CONSTRAINT reviews_rating_valid CHECK (rating BETWEEN 1 AND 5)
);

-- 全部建表成功後才正式提交交易。
COMMIT;
