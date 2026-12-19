-- 豪華訂房系統 V3.0（Option A）：7 個強實體集、8 張正規化關聯表（3NF/BCNF）。
-- 相容版本：PostgreSQL 16 / 17 / 18（含 Azure Database for PostgreSQL）。
-- 變更重點：
--   1. 移除無真實金流與員工權限之 payments 表，改採「現場付款預約制（Pay-at-Hotel）」。
--   2. 新增實體 amenities 與多對多橋接表 room_type_amenities，消除設施多值屬性並提供 AI 語意知識。
--   3. 新增實體 room_schedules 取代寫死之 rooms.current_status，支援日期區間清潔／維修排程。
--   4. 擴充 room_types 規格欄位（坪數、床型、樓層、窗戶景觀、採光說明、詳細介紹）。
BEGIN;

-- 1. 房型（Room Types）
CREATE TABLE room_types (
    type_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name TEXT NOT NULL,
    description TEXT,
    base_price NUMERIC(12, 2) NOT NULL,
    capacity INTEGER NOT NULL,
    area_sqm INTEGER NOT NULL DEFAULT 25,
    bed_config TEXT NOT NULL DEFAULT '標準雙人床',
    floor_range TEXT NOT NULL DEFAULT '2F–6F',
    window_view TEXT NOT NULL DEFAULT '市景對外窗',
    lighting_note TEXT NOT NULL DEFAULT '自然採光良好',
    detailed_intro TEXT,
    CONSTRAINT room_types_price_valid CHECK (base_price >= 0 AND base_price <> 'NaN'::numeric),
    CONSTRAINT room_types_capacity_positive CHECK (capacity > 0),
    CONSTRAINT room_types_area_positive CHECK (area_sqm > 0)
);

-- 2. 房型設施字典（Amenities，解決 1NF 多值屬性並支援語意檢索）
CREATE TABLE amenities (
    amenity_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    description TEXT
);

-- 3. 房型與設施多對多關聯表（M:N Bridge Table，複合主鍵）
CREATE TABLE room_type_amenities (
    type_id INTEGER NOT NULL REFERENCES room_types (type_id) ON DELETE CASCADE,
    amenity_id INTEGER NOT NULL REFERENCES amenities (amenity_id) ON DELETE CASCADE,
    PRIMARY KEY (type_id, amenity_id)
);

-- 4. 實體客房（Rooms，併發鎖根；清潔／維修已移至 room_schedules）
CREATE TABLE rooms (
    room_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_number TEXT NOT NULL UNIQUE,
    type_id INTEGER NOT NULL REFERENCES room_types (type_id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

-- 5. 房務排程（Room Schedules：半開區間 [start_date, end_date) 清潔／維修）
CREATE TABLE room_schedules (
    schedule_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms (room_id),
    block_type TEXT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT room_schedules_type_valid CHECK (block_type IN ('Cleaning', 'Maintenance')),
    CONSTRAINT room_schedules_dates_valid CHECK (end_date > start_date)
);

-- 6. 房客（Guests）
CREATE TABLE guests (
    guest_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    identification_number TEXT
);

-- 7. 訂房（Reservations：現場付款預約制，預設 Confirmed，支援入住前隨時取消）
CREATE TABLE reservations (
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id INTEGER NOT NULL REFERENCES guests (guest_id),
    room_id INTEGER NOT NULL REFERENCES rooms (room_id),
    check_in_date DATE NOT NULL,
    check_out_date DATE NOT NULL,
    total_price NUMERIC(12, 2) NOT NULL,
    status TEXT NOT NULL DEFAULT 'Confirmed',
    guest_count INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cancelled_at TIMESTAMPTZ,
    CONSTRAINT reservations_dates_valid CHECK (check_out_date > check_in_date),
    CONSTRAINT reservations_price_valid CHECK (total_price >= 0 AND total_price <> 'NaN'::numeric),
    CONSTRAINT reservations_guest_count_positive CHECK (guest_count > 0),
    CONSTRAINT reservations_status_valid CHECK (status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled'))
);

-- 8. 住宿評價（Reviews：每筆訂單最多一則，1:0..1）
CREATE TABLE reviews (
    review_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reservation_id INTEGER NOT NULL UNIQUE REFERENCES reservations (reservation_id),
    rating SMALLINT NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT reviews_rating_valid CHECK (rating BETWEEN 1 AND 5)
);

COMMIT;
