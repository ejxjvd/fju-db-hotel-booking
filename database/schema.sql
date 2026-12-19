-- 豪華訂房網站：請在 pgAdmin 4 選取 hotel_booking 資料庫後整份執行。
-- 使用單一交易建立六張表。若有同名資料表，保留原表並中止交易。
BEGIN;

-- 房型：基本房價可以是零，容納人數至少為一人。
CREATE TABLE room_types (
    type_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_name TEXT NOT NULL,
    description TEXT,
    base_price NUMERIC(12, 2) NOT NULL,
    capacity INTEGER NOT NULL,
    CONSTRAINT room_types_price_valid CHECK (base_price >= 0 AND base_price <> 'NaN'::numeric),
    CONSTRAINT room_types_capacity_positive CHECK (capacity > 0)
);

-- 客房：房號以文字保存，保留前導零及英文字母。
CREATE TABLE rooms (
    room_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_number TEXT NOT NULL UNIQUE,
    type_id INTEGER NOT NULL REFERENCES room_types (type_id),
    current_status TEXT NOT NULL
);

-- 房客：電話和證件號碼以文字保存，方便保留原始格式。
CREATE TABLE guests (
    guest_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    identification_number TEXT
);

-- 訂房：每筆訂房對應一位房客及一間客房，至少入住一晚。
CREATE TABLE reservations (
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id INTEGER NOT NULL REFERENCES guests (guest_id),
    room_id INTEGER NOT NULL REFERENCES rooms (room_id),
    check_in_date DATE NOT NULL,
    check_out_date DATE NOT NULL,
    total_price NUMERIC(12, 2) NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT reservations_dates_valid CHECK (check_out_date > check_in_date),
    CONSTRAINT reservations_price_valid CHECK (total_price >= 0 AND total_price <> 'NaN'::numeric)
);

-- 付款：同一筆訂房可有多筆付款紀錄，尚未付款時可留空付款時間。
CREATE TABLE payments (
    payment_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reservation_id INTEGER NOT NULL REFERENCES reservations (reservation_id),
    amount NUMERIC(12, 2) NOT NULL,
    payment_method TEXT NOT NULL,
    payment_status TEXT NOT NULL,
    payment_date TIMESTAMPTZ,
    CONSTRAINT payments_amount_valid CHECK (amount >= 0 AND amount <> 'NaN'::numeric)
);

-- 評價：每筆訂房最多一則評價，評分為一至五的整數。
CREATE TABLE reviews (
    review_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reservation_id INTEGER NOT NULL UNIQUE REFERENCES reservations (reservation_id),
    rating SMALLINT NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT reviews_rating_valid CHECK (rating BETWEEN 1 AND 5)
);

COMMIT;