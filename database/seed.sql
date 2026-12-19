-- 在 hotel_booking 執行整份檔案。日期以首次匯入當天為準。
BEGIN;
SET LOCAL search_path = public;
SET LOCAL TIME ZONE 'Asia/Taipei';

-- 固定檢查與寫入的順序，避免兩個視窗同時匯入。
LOCK TABLE room_types, rooms, guests, reservations, payments, reviews
    IN SHARE ROW EXCLUSIVE MODE;

DO $seed$
DECLARE
    guest_count integer;
    inserted_count integer;
BEGIN
    -- 專用信箱為批次識別，跨日重跑也不重新產生訂單。
    SELECT count(*) INTO guest_count FROM guests
    WHERE email LIKE 'hb4-%@example.invalid';
    IF guest_count = 10 AND (
        SELECT count(DISTINCT email) FROM guests
        WHERE email ~ '^hb4-(0[1-9]|10)@example[.]invalid$'
    ) = 10 THEN
        RAISE NOTICE '已找到本批十個測試信箱，略過匯入。請執行 verify.sql 核對資料。';
        RETURN;
    ELSIF guest_count > 0 THEN
        RAISE EXCEPTION '測試信箱有衝突或資料不完整，請先核對 guests。';
    END IF;

    -- 房型名稱沒有唯一限制，遇到既有同名房型時停止，避免錯誤配對。
    IF EXISTS (SELECT FROM room_types WHERE type_name IN
        ('標準單人房','豪華雙人房','尊爵雙人房','豪華四人房','總統套房')) THEN
        RAISE EXCEPTION '已有同名房型，請先核對 room_types。';
    END IF;

    INSERT INTO room_types (type_name, description, base_price, capacity) VALUES
        ('標準單人房','單人床搭配明亮書桌與閱讀燈，適合出差或獨自旅行。',1800,1),
        ('豪華雙人房','配有雙人床、窗邊沙發與獨立淋浴間，適合兩人輕鬆度假。',2500,2),
        ('尊爵雙人房','高樓層景觀房，設有加大雙人床、景觀浴缸與雙人休憩區。',3500,2),
        ('豪華四人房','兩張雙人床搭配寬敞收納空間與共享餐桌，方便親友同遊。',4500,4),
        ('總統套房','設有兩間臥室、獨立客廳與私人露台，可欣賞城市夜景。',8800,4);

    -- 以名稱查回自動產生的房型編號。既有房號若衝突，唯一限制會中止整筆交易。
    INSERT INTO rooms (room_number, type_id, current_status)
    SELECT v.num, t.type_id, v.state
    FROM (VALUES
        ('201','標準單人房','Available'),
        ('202','標準單人房','Cleaning'),
        ('203','標準單人房','Available'),
        ('301','豪華雙人房','Available'),
        ('302','豪華雙人房','Available'),
        ('303','豪華雙人房','Maintenance'),
        ('401','尊爵雙人房','Available'),
        ('402','尊爵雙人房','Available'),
        ('403','尊爵雙人房','Cleaning'),
        ('501','豪華四人房','Available'),
        ('502','豪華四人房','Available'),
        ('503','豪華四人房','Available'),
        ('601','總統套房','Available'),
        ('602','總統套房','Maintenance')
    ) AS v(num, name, state)
    JOIN room_types t ON t.type_name = v.name;
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 14 THEN RAISE EXCEPTION '房間筆數異常'; END IF;

    -- 以下姓名均為虛構，使用保留網域與模擬電話，證件欄位留空。
    INSERT INTO guests (first_name, last_name, email, phone)
    SELECT v.given, v.family, 'hb4-' || v.code || '@example.invalid', 'TEST-PHONE-' || v.code
    FROM (VALUES
        ('01','星禾','林'), ('02','晴嵐','陳'), ('03','沐川','黃'),
        ('04','知夏','張'), ('05','雲澄','吳'), ('06','映海','周'),
        ('07','若竹','許'), ('08','晨光','蔡'), ('09','冬青','李'),
        ('10','雨棠','王')
    ) AS v(code, given, family);

    -- 日期偏移量單位為天。新房號沒有舊訂單，有效住宿區間以退房日為開放端點。
    INSERT INTO reservations
        (guest_id, room_id, check_in_date, check_out_date, total_price, status, created_at)
    SELECT g.guest_id, r.room_id, CURRENT_DATE + v.arrival, CURRENT_DATE + v.departure,
           (v.departure - v.arrival) * t.base_price, v.state,
           CURRENT_DATE + v.booked + TIME '10:00'
    FROM (VALUES
        ('01','201',-42,-40,-50,'Completed'),
        ('02','301',-32,-29,-45,'Completed'),
        ('03','401',-22,-20,-35,'Completed'),
        ('04','501',-13,-10,-24,'Completed'),
        ('05','601', -5, -4,-18,'Completed'),
        ('06','201',  3,  5, -6,'Confirmed'),
        ('07','302',  7, 10, -5,'Confirmed'),
        ('08','402', 12, 14, -3,'Pending'),
        ('09','502', 18, 22, -2,'Confirmed'),
        ('10','301', 25, 26, -1,'Cancelled')
    ) AS v(code, num, arrival, departure, booked, state)
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    JOIN rooms r ON r.room_number = v.num
    JOIN room_types t ON t.type_id = r.type_id;
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 10 THEN RAISE EXCEPTION '訂房筆數異常'; END IF;

    IF EXISTS (
        SELECT FROM reservations a JOIN reservations b
          ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
        JOIN guests g ON g.guest_id = a.guest_id
        WHERE g.email LIKE 'hb4-%@example.invalid'
          AND a.status <> 'Cancelled' AND b.status <> 'Cancelled'
          AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date
    ) THEN RAISE EXCEPTION '同房有效訂單日期重疊'; END IF;

    -- 五筆退房時結清、三筆預付、一筆待付。取消的訂單不建立付款。
    INSERT INTO payments (reservation_id, amount, payment_method, payment_status, payment_date)
    SELECT b.reservation_id, b.total_price,
           CASE WHEN b.status = 'Completed' THEN 'Cash'
                WHEN b.status = 'Pending' THEN 'BankTransfer' ELSE 'CreditCard' END,
           CASE WHEN b.status = 'Pending' THEN 'Pending' ELSE 'Paid' END,
           CASE WHEN b.status = 'Completed' THEN b.check_out_date + TIME '11:00'
                WHEN b.status = 'Confirmed' THEN b.created_at + INTERVAL '10 minutes' END
    FROM reservations b JOIN guests g USING (guest_id)
    WHERE g.email LIKE 'hb4-%@example.invalid' AND b.status <> 'Cancelled';
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 9 THEN RAISE EXCEPTION '付款筆數異常'; END IF;

    -- 每位測試房客只有一筆訂單，僅在完成住宿後的隔天留下評價。
    INSERT INTO reviews (reservation_id, rating, comment, created_at)
    SELECT b.reservation_id, v.stars, v.body, b.check_out_date + 1 + TIME '15:00'
    FROM (VALUES
        ('01',4,'書桌夠大，晚上看資料很方便，希望多一個插座。'),
        ('02',5,'窗邊沙發很舒服，兩個人坐著喝茶剛剛好。'),
        ('03',4,'浴缸看得到夜景，放水速度稍慢。'),
        ('04',3,'四個人的行李都放得下，走廊的聲音有點明顯。'),
        ('05',5,'露台視野很好，兩間臥室讓家人能各自休息。')
    ) AS v(code, stars, body)
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    JOIN reservations b ON b.guest_id = g.guest_id
    WHERE b.status = 'Completed' AND b.check_out_date < CURRENT_DATE;
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 5 THEN RAISE EXCEPTION '評價筆數異常'; END IF;
END;
$seed$;

COMMIT;