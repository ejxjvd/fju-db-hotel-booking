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
    IF guest_count = 25 AND (
        SELECT count(DISTINCT email) FROM guests
        WHERE email ~ '^hb4-(0[1-9]|1[0-9]|2[0-5])@example[.]invalid$'
    ) = 25 THEN
        RAISE NOTICE '已找到本批 25 個測試信箱，略過匯入。請執行 verify.sql 核對資料。';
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
        ('10','雨棠','王'), ('11','澄溪','鄭'), ('12','安然','謝'),
        ('13','語桐','洪'), ('14','思遠','邱'), ('15','允浩','廖'),
        ('16','沁妤','賴'), ('17','子軒','徐'), ('18','品睿','蘇'),
        ('19','樂芙','葉'), ('20','柏言','莊'), ('21','心潔','呂'),
        ('22','佑庭','江'), ('23','書雅','何'), ('24','家銘','羅'),
        ('25','靜宜','高')
    ) AS v(code, given, family);

    -- 日期偏移量單位為天。涵蓋過去 60 天已完成訂單（22 筆）、當日入住（2 筆）、未來預訂（3 筆）與取消（1 筆）。
    -- 所有非 Cancelled 訂單於同房號均採半開區間 [check_in, check_out)，嚴格零重疊。
    INSERT INTO reservations
        (guest_id, room_id, check_in_date, check_out_date, total_price, status, created_at)
    SELECT g.guest_id, r.room_id, CURRENT_DATE + v.arrival, CURRENT_DATE + v.departure,
           (v.departure - v.arrival) * t.base_price, v.state,
           CURRENT_DATE + v.booked + TIME '10:00'
    FROM (VALUES
        -- 標準單人房 (2F, NT$1,800) — 4 Completed
        ('01','201',-55,-53,-60,'Completed'),
        ('02','203',-44,-41,-50,'Completed'),
        ('03','201',-28,-26,-34,'Completed'),
        ('04','203',-12,-10,-19,'Completed'),
        -- 豪華雙人房 (3F, NT$2,500) — 5 Completed
        ('05','301',-52,-50,-59,'Completed'),
        ('06','302',-40,-37,-47,'Completed'),
        ('07','301',-25,-23,-31,'Completed'),
        ('08','302',-16,-14,-22,'Completed'),
        ('09','301', -6, -4,-13,'Completed'),
        -- 尊爵雙人房 (4F, NT$3,500) — 5 Completed
        ('10','401',-50,-48,-57,'Completed'),
        ('11','402',-36,-34,-42,'Completed'),
        ('12','401',-23,-20,-29,'Completed'),
        ('13','402',-15,-13,-21,'Completed'),
        ('14','401', -5, -3,-12,'Completed'),
        -- 豪華四人房 (5F, NT$4,500) — 4 Completed
        ('15','501',-47,-45,-54,'Completed'),
        ('16','502',-31,-28,-38,'Completed'),
        ('17','503',-19,-17,-26,'Completed'),
        ('18','502', -8, -6,-15,'Completed'),
        -- 總統套房 (6F, NT$8,800) — 4 Completed
        ('19','601',-46,-44,-53,'Completed'),
        ('20','601',-30,-29,-37,'Completed'),
        ('21','601',-14,-12,-21,'Completed'),
        ('22','601', -4, -2,-10,'Completed'),
        -- 當日入住中（2 筆，用於房態圖即時標示藍色已預訂）
        ('23','301', -1,  2, -6,'Confirmed'),
        ('24','501',  0,  2, -4,'Confirmed'),
        -- 未來有效訂單（3 筆，含回訪房客 06、08）與取消（1 筆，房客 10）
        ('25','201',  3,  5, -5,'Confirmed'),
        ('06','302',  7, 10, -5,'Confirmed'),
        ('08','402', 12, 14, -3,'Pending'),
        ('10','301', 25, 26, -1,'Cancelled')
    ) AS v(code, num, arrival, departure, booked, state)
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    JOIN rooms r ON r.room_number = v.num
    JOIN room_types t ON t.type_id = r.type_id;
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 28 THEN RAISE EXCEPTION '訂房筆數異常'; END IF;

    IF EXISTS (
        SELECT FROM reservations a JOIN reservations b
          ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
        JOIN guests g ON g.guest_id = a.guest_id
        WHERE g.email LIKE 'hb4-%@example.invalid'
          AND a.status <> 'Cancelled' AND b.status <> 'Cancelled'
          AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date
    ) THEN RAISE EXCEPTION '同房有效訂單日期重疊'; END IF;

    -- 22 筆退房結清、4 筆預付確認、1 筆待付；取消訂單不建立付款。
    INSERT INTO payments (reservation_id, amount, payment_method, payment_status, payment_date)
    SELECT b.reservation_id, b.total_price,
           CASE WHEN b.status = 'Completed' AND (b.reservation_id % 2 = 0) THEN 'Cash'
                WHEN b.status = 'Completed' THEN 'CreditCard'
                WHEN b.status = 'Pending' THEN 'BankTransfer' ELSE 'CreditCard' END,
           CASE WHEN b.status = 'Pending' THEN 'Pending' ELSE 'Paid' END,
           CASE WHEN b.status = 'Completed' THEN b.check_out_date + TIME '11:00'
                WHEN b.status = 'Confirmed' THEN b.created_at + INTERVAL '10 minutes' END
    FROM reservations b JOIN guests g USING (guest_id)
    WHERE g.email LIKE 'hb4-%@example.invalid' AND b.status <> 'Cancelled';
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 27 THEN RAISE EXCEPTION '付款筆數異常'; END IF;

    -- 22 則真實感住宿評價（每種房型 4 至 5 則，均於完成住宿隔日留評）。
    INSERT INTO reviews (reservation_id, rating, comment, created_at)
    SELECT b.reservation_id, v.stars, v.body, b.check_out_date + 1 + TIME '15:00'
    FROM (VALUES
        ('01',4,'書桌夠大，晚上整理簡報很方便，若床頭多一個插座會更好。'),
        ('02',5,'出差連續住三晚很安靜，採光與閱讀燈亮度都讓人滿意。'),
        ('03',4,'單人空間設計俐落，浴室水壓充足，性價比很高。'),
        ('04',3,'地點方便且價格實惠，但靠近電梯口偶爾會聽見腳步聲。'),
        ('05',5,'窗邊沙發非常舒服，兩個人坐著喝茶聊天剛剛好。'),
        ('06',4,'房內整潔度很好，衣櫃空間夠放兩個大行李箱。'),
        ('07',5,'床墊軟硬適中睡得超好，下次來台北還會優先回住！'),
        ('08',4,'淋浴間乾濕分離做得不錯，空調風向也很柔和。'),
        ('09',5,'櫃檯服務親切，入住與退房流程快速，整體體驗極佳。'),
        ('10',5,'高樓層視野遼闊，景觀浴缸泡澡看夜景真的很療癒。'),
        ('11',4,'加大雙人床非常寬敞，休憩區適合晚上小酌放鬆。'),
        ('12',4,'夜景漂亮、備品齊全，唯獨浴缸放水速度稍微偏慢。'),
        ('13',5,'紀念日入住非常驚喜，隔音極佳完全不受外面干擾。'),
        ('14',4,'雙人沙發很舒適，若能增加更多掛衣勾會更貼心。'),
        ('15',3,'四個人的行李都放得下，但尖峰時段走廊聲音略明顯。'),
        ('16',4,'共享餐桌很實用，家人買宵夜回來聚在一起吃很方便。'),
        ('17',5,'帶長輩跟小孩都很滿意，兩張雙人床寬敞且清潔徹底。'),
        ('18',4,'收納櫃設計豐富，四個人住兩晚也不覺得擁擠。'),
        ('19',5,'露台視野無敵，兩間臥室讓全家大小都能各自好好休息。'),
        ('20',5,'獨立客廳氣派又溫馨，夜景一覽無遺，值得特別的日子體驗。'),
        ('21',4,'整體硬體維護得不錯，餐桌與沙發區很適合小型聚會。'),
        ('22',5,'服務細節無可挑剔，私人露台看城市燈光令人難忘。')
    ) AS v(code, stars, body)
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    JOIN reservations b ON b.guest_id = g.guest_id
    WHERE b.status = 'Completed' AND b.check_out_date < CURRENT_DATE;
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    IF inserted_count <> 22 THEN RAISE EXCEPTION '評價筆數異常'; END IF;
END;
$seed$;

COMMIT;
