-- ============================================================================
-- 豪華訂房系統 V3.0 種子資料（7 實體 8 表 · 動態台北日期 · 真實格式台灣測試電話）
-- 在 hotel_booking 執行整份檔案。
-- 整批測試資料在同一筆交易內匯入；如果筆數或衝突檢查失敗，避免留下不完整的資料。
-- (這為測試訂單指令，並非實作內容)
-- ============================================================================
BEGIN;
-- SET LOCAL 的設定只影響這次交易；CURRENT_DATE 會以台北日期為準。
SET LOCAL search_path = public;
-- 設定欄位或目前連線的執行環境：SET LOCAL TIME ZONE 'Asia/Taipei';。
SET LOCAL TIME ZONE 'Asia/Taipei';

-- 匯入時先鎖定相關表，避免其他交易同時修改這批要建立的資料。
LOCK TABLE room_types, amenities, room_type_amenities, rooms, room_schedules, guests, reservations, reviews
    -- 指定此查詢／程序需要的欄位、運算或值：IN SHARE ROW EXCLUSIVE MODE;。
    IN SHARE ROW EXCLUSIVE MODE;

-- 執行匿名資料庫程序區塊：DO $seed$。
DO $seed$
-- 宣告程序區塊需要用的變數：DECLARE。
DECLARE
    -- 定義 入住人數 欄位，型別為 INTEGER。
    guest_count integer;
    -- 定義 inserted_count 欄位，型別為 INTEGER。
    inserted_count integer;
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 先用測試信箱識別同一批種子資料，不把一般客人算進去。
    SELECT count(*) INTO guest_count FROM guests
    -- 篩選符合條件的資料列：WHERE email LIKE 'hb4-%@example.invalid';。
    WHERE email LIKE 'hb4-%@example.invalid';
    -- 如果全部 25 個預期測試信箱都存在，就直接略過；只存在部分則停止，避免重複匯入。
    IF guest_count = 25 AND (
        -- 選出查詢需要的欄位或運算結果：SELECT count(DISTINCT email) FROM guests。
        SELECT count(DISTINCT email) FROM guests
        -- 篩選符合條件的資料列：WHERE email ~ '^hb4-(0[1-9]|1[0-9]|2[0-5])@example[.]invalid$'。
        WHERE email ~ '^hb4-(0[1-9]|1[0-9]|2[0-5])@example[.]invalid$'
    -- 指定此查詢／程序需要的欄位、運算或值：) = 25 THEN。
    ) = 25 THEN
        -- 由資料庫提出提示或例外訊息：RAISE NOTICE '已找到本批 25 個測試信箱，略過匯入。';。
        RAISE NOTICE '已找到本批 25 個測試信箱，略過匯入。';
        -- 回傳程序執行結果：RETURN;。
        RETURN;
    -- 前面的條件不成立時繼續判斷：ELSIF guest_count > 0 THEN。
    ELSIF guest_count > 0 THEN
        -- 由資料庫提出提示或例外訊息：RAISE EXCEPTION '測試信箱有衝突或資料不完整，請先核對 guests。';。
        RAISE EXCEPTION '測試信箱有衝突或資料不完整，請先核對 guests。';
    END IF;

    -- 1. 5 種房型（含豐富內頁規格：坪數、床型、樓層、窗戶景觀、採光與詳細介紹）
    -- 房型的窗景、採光和詳細介紹會給網站展示，也提供 AI 判斷「落地窗」等需求的依據。
    INSERT INTO room_types (
        -- 指定此查詢／程序需要的欄位、運算或值：type_name, description, base_price, capacity,。
        type_name, description, base_price, capacity,
        -- 指定此查詢／程序需要的欄位、運算或值：area_sqm, bed_config, floor_range, window_view, lighting_note, detailed_intro。
        area_sqm, bed_config, floor_range, window_view, lighting_note, detailed_intro
    ) VALUES
        (
            '標準單人房',
            '單人床搭配明亮書桌與閱讀燈，適合出差或獨自旅行。',
            1800, 1, 18, '加大單人床 (120×200 cm)', '2F',
            '朝東靜巷對外窗（附雙層隔音與遮光簾）',
            '上午自然採光充足，窗前設有護眼閱讀燈與寬敞書桌。',
            '專為商務出差與獨旅設計的靜謐空間。每間皆配置獨立對外窗、雙層氣密隔音窗框與全室高速免費 Wi-Fi，書桌區備有充足插座與柔和檯燈，兼顧專注辦公與安穩睡眠。'
        ),
        (
            '豪華雙人房',
            '配有雙人床、窗邊沙發與獨立淋浴間，適合兩人輕鬆度假。',
            2500, 2, 26, '標準雙人床 (160×200 cm)', '3F',
            '大面寬景觀窗戶（自然採光佳、城市綠蔭視野）',
            '全天候明亮通透，大片對外窗搭配透光紗簾與遮光布簾。',
            '三樓溫馨寬敞的雙人空間，最大特色為整排明亮窗戶與窗邊休憩沙發，白天可享受充沛自然陽光閱讀品茶，夜晚拉上遮光簾即安靜放鬆。衛浴採乾濕分離獨立淋浴設計。'
        ),
        (
            '尊爵雙人房',
            '高樓層景觀房，設有加大雙人床、景觀浴缸與雙人休憩區。',
            3500, 2, 34, '加大雙人床 (180×200 cm)', '4F',
            '高樓層整面大片落地窗（開闊市景與夜景）',
            '高透光雙面採光格局，自然光極為充沛，夕陽與夜景一覽無遺。',
            '位於四樓高樓層的旗艦雙人房型，採用高透光整面落地玻璃窗與雙層氣密隔音設計，讓陽光柔和灑落於加大雙人床與窗邊景觀浴缸旁。極適合紀念日渡假或重視採光視野的旅客。'
        ),
        (
            '豪華四人房',
            '兩張雙人床搭配寬敞收納空間與共享餐桌，方便親友同遊。',
            4500, 4, 42, '兩張標準雙人床 (160×200 cm ×2)', '5F',
            '雙面採光寬幅窗戶（遠眺都會天際線）',
            '明亮寬闊、對流順暢，白天幾乎不需開燈即可閱讀用餐。',
            '專為親子家庭與好友團體打造的 42 平方公尺寬敞空間，設有共享四人餐桌、大容量行李收納櫃與雙面大窗，搭配雙層隔音與乾濕分離衛浴，多人入住依舊舒適不擁擠。'
        ),
        (
            '總統套房',
            '設有兩間臥室、獨立客廳與私人露台，可欣賞城市夜景。',
            8800, 4, 78, '兩間獨立主臥（各含加大雙人床）', '6F',
            '270 度全景高透光落地窗＋私人景觀露台',
            '全館最佳高透光與通透度，三面自然採光並直通戶外景觀露台。',
            '頂樓六樓獨享的 78 平方公尺頂級套房，擁有兩間獨立隔音臥室、氣派起居客廳、餐桌吧台與私人露台。270 度大片落地玻璃窗帶來極致高透光視野，白天俯瞰城市、夜晚飽覽燈海。'
        );

    -- 2. 12 項正規化設施字典（4 大分類）
    -- 把常見設施集中管理，後面用房型和設施的 ID 建多對多關係。
    INSERT INTO amenities (name, category, description) VALUES
        ('大片落地窗', '採光與景觀', '整面落地玻璃窗設計，開闊視野無遮蔽。'),
        ('高自然採光', '採光與景觀', '白天日照充沛、室內明亮通透。'),
        ('高樓層夜景', '採光與景觀', '中高樓層可遠眺都會天際線與夜晚燈海。'),
        ('私人景觀露台', '採光與景觀', '獨立戶外露台，適合晨間咖啡與夜賞城市。'),
        ('景觀浴缸', '衛浴與休憩', '臨窗獨立深泡浴缸，兼顧隱私與景觀。'),
        ('乾濕分離淋浴', '衛浴與休憩', '獨立玻璃淋浴間，保持衛浴乾爽防滑。'),
        ('窗邊休憩沙發', '衛浴與休憩', '緊鄰大窗的舒適沙發區，適合閱讀或品茶。'),
        ('獨立工作書桌', '商務與連線', '寬敞書桌搭配護眼檯燈與多組插座。'),
        ('高速免費 Wi-Fi', '商務與連線', '全房型光纖無線網路，穩定支援遠端會議。'),
        ('雙層氣密隔音', '商務與連線', '雙層中空玻璃窗框，顯著隔絕街道噪音。'),
        ('共享餐桌區', '家庭與空間', '寬大四人以上餐桌，方便外帶餐點與聚會。'),
        ('獨立起居客廳', '家庭與空間', '臥室與客廳分區，兼顧多人同行與個人隱私。');

    -- 3. 多對多房型設施關聯（31 筆）
    -- 新增資料到指定資料表：INSERT INTO room_type_amenities (type_id, amenity_id)。
    INSERT INTO room_type_amenities (type_id, amenity_id)
    -- 先列出名稱配對，再 JOIN 查出真正的 ID，不假設資料庫的自動編號一定從 1 開始。
    SELECT t.type_id, a.amenity_id
    -- 指定資料來源：FROM (VALUES。
    FROM (VALUES
        -- 標準單人房 (5)
        ('標準單人房','高自然採光'),
        ('標準單人房','乾濕分離淋浴'),
        ('標準單人房','獨立工作書桌'),
        ('標準單人房','高速免費 Wi-Fi'),
        ('標準單人房','雙層氣密隔音'),
        -- 豪華雙人房 (6)
        ('豪華雙人房','高自然採光'),
        ('豪華雙人房','乾濕分離淋浴'),
        ('豪華雙人房','窗邊休憩沙發'),
        ('豪華雙人房','獨立工作書桌'),
        ('豪華雙人房','高速免費 Wi-Fi'),
        ('豪華雙人房','雙層氣密隔音'),
        -- 尊爵雙人房 (7)
        ('尊爵雙人房','大片落地窗'),
        ('尊爵雙人房','高自然採光'),
        ('尊爵雙人房','高樓層夜景'),
        ('尊爵雙人房','景觀浴缸'),
        ('尊爵雙人房','窗邊休憩沙發'),
        ('尊爵雙人房','高速免費 Wi-Fi'),
        ('尊爵雙人房','雙層氣密隔音'),
        -- 豪華四人房 (6)
        ('豪華四人房','高自然採光'),
        ('豪華四人房','高樓層夜景'),
        ('豪華四人房','乾濕分離淋浴'),
        ('豪華四人房','高速免費 Wi-Fi'),
        ('豪華四人房','雙層氣密隔音'),
        ('豪華四人房','共享餐桌區'),
        -- 總統套房 (8)
        ('總統套房','大片落地窗'),
        ('總統套房','高自然採光'),
        ('總統套房','高樓層夜景'),
        ('總統套房','私人景觀露台'),
        ('總統套房','景觀浴缸'),
        ('總統套房','高速免費 Wi-Fi'),
        ('總統套房','雙層氣密隔音'),
        ('總統套房','獨立起居客廳')
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(tname, aname)。
    ) AS v(tname, aname)
    -- 依後面的關聯條件連接資料表：JOIN room_types t ON t.type_name = v.tname。
    JOIN room_types t ON t.type_name = v.tname
    -- 依後面的關聯條件連接資料表：JOIN amenities a ON a.name = v.aname;。
    JOIN amenities a ON a.name = v.aname;
    -- 取得剛新增的筆數，與預期不符就拋出錯誤，整批匯入不會成功提交。
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    -- 判斷程序執行條件，成立才執行對應區塊：IF inserted_count <> 32 THEN RAISE EXCEPTION '房型設施關聯筆數異常：%', inserted_count…。
    IF inserted_count <> 32 THEN RAISE EXCEPTION '房型設施關聯筆數異常：%', inserted_count; END IF;

    -- 4. 14 間實體客房（移除靜態清潔／維修鎖死，統一交由 room_schedules 管理）
    -- 房號與房型名稱分開定義，JOIN 後才存入 type_id。
    INSERT INTO rooms (room_number, type_id, is_active)
    -- 選出查詢需要的欄位或運算結果：SELECT v.num, t.type_id, TRUE。
    SELECT v.num, t.type_id, TRUE
    -- 指定資料來源：FROM (VALUES。
    FROM (VALUES
        
        ('201','標準單人房'), ('202','標準單人房'), ('203','標準單人房'),
        ('301','豪華雙人房'), ('302','豪華雙人房'), ('303','豪華雙人房'),
        ('401','尊爵雙人房'), ('402','尊爵雙人房'), ('403','尊爵雙人房'),
        ('501','豪華四人房'), ('502','豪華四人房'), ('503','豪華四人房'),
        ('601','總統套房'),   ('602','總統套房')
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(num, name)。
    ) AS v(num, name)
    -- 依後面的關聯條件連接資料表：JOIN room_types t ON t.type_name = v.name;。
    JOIN room_types t ON t.type_name = v.name;
    -- 取得前一個 SQL 指令執行後的資訊：GET DIAGNOSTICS inserted_count = ROW_COUNT;。
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    -- 判斷程序執行條件，成立才執行對應區塊：IF inserted_count <> 14 THEN RAISE EXCEPTION '房間筆數異常'; END IF;。
    IF inserted_count <> 14 THEN RAISE EXCEPTION '房間筆數異常'; END IF;

    -- 5. 6 筆具起訖日期之動態清潔／維修排程（未來區間外仍可正常預訂！）
    -- 用今天加上偏移天數建立排程，因此每次在新環境匯入都能展示現在與未來的房態。
    INSERT INTO room_schedules (room_id, block_type, start_date, end_date, reason)
    -- 選出查詢需要的欄位或運算結果：SELECT r.room_id, v.btype, CURRENT_DATE + v.sd, CURRENT_DATE + v.ed, v.why。
    SELECT r.room_id, v.btype, CURRENT_DATE + v.sd, CURRENT_DATE + v.ed, v.why
    -- 指定資料來源：FROM (VALUES。
    FROM (VALUES
        
        ('202','Cleaning',    0,  1, '退房深度清潔與床品換洗'),
        ('403','Cleaning',    0,  1, '高樓層落地窗潔淨保養'),
        ('303','Maintenance', 0,  2, '空調濾網與溫控模組檢修'),
        ('602','Maintenance', 0,  3, '露台排水與景觀燈具維護'),
        ('203','Maintenance',15, 17, '排程油漆翻新與隔音條更換'),
        ('503','Cleaning',   20, 21, '定期地毯蒸氣殺菌清潔')
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(num, btype, sd, ed, why)。
    ) AS v(num, btype, sd, ed, why)
    -- 依後面的關聯條件連接資料表：JOIN rooms r ON r.room_number = v.num;。
    JOIN rooms r ON r.room_number = v.num;
    -- 取得前一個 SQL 指令執行後的資訊：GET DIAGNOSTICS inserted_count = ROW_COUNT;。
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    -- 判斷程序執行條件，成立才執行對應區塊：IF inserted_count <> 6 THEN RAISE EXCEPTION '房務排程筆數異常'; END IF;。
    IF inserted_count <> 6 THEN RAISE EXCEPTION '房務排程筆數異常'; END IF;

    -- 6. 25 位虛構房客（使用台灣保留測試號段 0900-000-001 ~ 0900-000-025）
    -- 新增資料到指定資料表：INSERT INTO guests (first_name, last_name, email, phone)。
    INSERT INTO guests (first_name, last_name, email, phone)
    -- 選出查詢需要的欄位或運算結果：SELECT v.given, v.family, 'hb4-' || v.code || '@example.invalid', '0900-000…。
    SELECT v.given, v.family, 'hb4-' || v.code || '@example.invalid', '0900-000-0' || v.code
    -- 指定資料來源：FROM (VALUES。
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
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(code, given, family);。
    ) AS v(code, given, family);

    -- 7. 32 筆訂房（25 Completed、6 Confirmed [含 2 筆當日入住 + 4 筆未來可取消]、1 Cancelled）
    -- 房客 01（0900-000-001 / hb4-01@example.invalid）同時擁有：
    --   (a) 1 筆已完成且已評價訂單（201, -27..-25）
    --   (b) 3 筆已完成但「待評價」訂單（203, -10..-8；302, -8..-6；401, -12..-10）→ 供多筆評價實測與課堂 Demo！
    --   (c) 1 筆未來 Confirmed 訂單（401, +18..+20）→ 供「我的訂房」取消實測！
    -- 設定不同訂單狀態與住宿期間，讓查詢、取消、評價和空房功能都有資料可測。
    INSERT INTO reservations
        -- 指定此查詢／程序需要的欄位、運算或值：(guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count, …。
        (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count, created_at, cancelled_at)
    -- 選出查詢需要的欄位或運算結果：SELECT g.guest_id, r.room_id, CURRENT_DATE + v.arrival, CURRENT_DATE + v.de…。
    SELECT g.guest_id, r.room_id, CURRENT_DATE + v.arrival, CURRENT_DATE + v.departure,
           -- 日期以今天為基準；住宿晚數乘上房型每晚價格，得到訂單總價。
           (v.departure - v.arrival) * t.base_price, v.state, v.gcnt,
           -- 指定此查詢／程序需要的欄位、運算或值：CURRENT_DATE + v.booked + TIME '10:00',。
           CURRENT_DATE + v.booked + TIME '10:00',
           -- 只有 Cancelled 的測試訂單會填取消時間，其他訂單保持 NULL。
           CASE WHEN v.state = 'Cancelled' THEN CURRENT_DATE + v.booked + INTERVAL '4 hours' END
    -- 指定資料來源：FROM (VALUES。
    FROM (VALUES
        -- 標準單人房 (2F, NT$1,800)
        
        ('01','201',-27,-25,-34,'Completed',1),
        ('01','203',-10, -8,-16,'Completed',1),
        ('01','302', -8, -6,-15,'Completed',2),
        ('01','401',-12,-10,-19,'Completed',2),
        ('02','203',-44,-41,-50,'Completed',1),
        ('03','201',-18,-16,-24,'Completed',1),
        ('04','203',-14,-12,-20,'Completed',1),
        -- 豪華雙人房 (3F, NT$2,500)
        ('05','301',-52,-50,-59,'Completed',2),
        ('06','302',-40,-37,-47,'Completed',2),
        ('07','301',-25,-23,-31,'Completed',2),
        ('08','302',-16,-14,-22,'Completed',2),
        ('09','301', -6, -4,-13,'Completed',2),
        -- 尊爵雙人房 (4F, NT$3,500)
        ('10','401',-50,-48,-57,'Completed',2),
        ('11','402',-36,-34,-42,'Completed',2),
        ('12','401',-23,-20,-29,'Completed',2),
        ('13','402',-15,-13,-21,'Completed',2),
        ('14','401', -5, -3,-12,'Completed',2),
        -- 豪華四人房 (5F, NT$4,500)
        ('15','501',-47,-45,-54,'Completed',4),
        ('16','502',-31,-28,-38,'Completed',3),
        ('17','503',-19,-17,-26,'Completed',4),
        ('18','502', -8, -6,-15,'Completed',4),
        -- 總統套房 (6F, NT$8,800)
        ('19','601',-46,-44,-53,'Completed',4),
        ('20','601',-30,-29,-37,'Completed',2),
        ('21','601',-14,-12,-21,'Completed',4),
        ('22','601', -4, -2,-10,'Completed',3),
        -- 當日入住中（2 筆）
        ('23','301', -1,  2, -6,'Confirmed',2),
        ('24','501',  0,  2, -4,'Confirmed',4),
        -- 未來可取消訂單（4 筆）+ 1 筆已取消
        ('25','201',  3,  5, -5,'Confirmed',1),
        ('06','302',  7, 10, -5,'Confirmed',2),
        ('08','402', 12, 14, -3,'Confirmed',2),
        ('01','401', 18, 20, -1,'Confirmed',2),
        ('10','301', 25, 26, -1,'Cancelled',2)
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(code, num, arrival, departure, booked, state, gcnt)。
    ) AS v(code, num, arrival, departure, booked, state, gcnt)
    -- 透過測試信箱和房號找到客人與實體房，再取得房型與價格。
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    -- 依後面的關聯條件連接資料表：JOIN rooms r ON r.room_number = v.num。
    JOIN rooms r ON r.room_number = v.num
    -- 依後面的關聯條件連接資料表：JOIN room_types t ON t.type_id = r.type_id;。
    JOIN room_types t ON t.type_id = r.type_id;
    -- 取得前一個 SQL 指令執行後的資訊：GET DIAGNOSTICS inserted_count = ROW_COUNT;。
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    -- 判斷程序執行條件，成立才執行對應區塊：IF inserted_count <> 32 THEN RAISE EXCEPTION '訂房筆數異常：%', inserted_count; EN…。
    IF inserted_count <> 32 THEN RAISE EXCEPTION '訂房筆數異常：%', inserted_count; END IF;

    -- 8. 雙表重疊防護檢核
    -- 把同房間的訂單兩兩比對（只比一次），排除取消訂單後檢查日期是否重疊。
    IF EXISTS (
        -- 選出查詢需要的欄位或運算結果：SELECT FROM reservations a JOIN reservations b。
        SELECT FROM reservations a JOIN reservations b
          -- 指定關聯或索引使用的條件：ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id。
          ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
        -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
        WHERE a.status <> 'Cancelled' AND b.status <> 'Cancelled'
          -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
          AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date
    -- 指定此查詢／程序需要的欄位、運算或值：) THEN RAISE EXCEPTION '同房有效訂單日期重疊'; END IF;。
    ) THEN RAISE EXCEPTION '同房有效訂單日期重疊'; END IF;

    -- 同樣檢查有效訂單是否撞到清潔或維修排程，避免一開始就匯入矛盾的房態。
    IF EXISTS (
        -- 選出查詢需要的欄位或運算結果：SELECT FROM reservations b JOIN room_schedules sc ON sc.room_id = b.room_id。
        SELECT FROM reservations b JOIN room_schedules sc ON sc.room_id = b.room_id
        -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
        WHERE b.status <> 'Cancelled'
          -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
          AND b.check_in_date < sc.end_date AND sc.start_date < b.check_out_date
    -- 指定此查詢／程序需要的欄位、運算或值：) THEN RAISE EXCEPTION '訂單與房務排程日期重疊'; END IF;。
    ) THEN RAISE EXCEPTION '訂單與房務排程日期重疊'; END IF;

    -- 9. 22 則真實住宿評價（房客 01 的 -10..-8 訂單刻意保留待評）
    -- 新增資料到指定資料表：INSERT INTO reviews (reservation_id, rating, comment, created_at)。
    INSERT INTO reviews (reservation_id, rating, comment, created_at)
    -- 把模擬評價時間放在退房隔天下午，配合住宿完成後才可評價的設計。
    SELECT b.reservation_id, v.stars, v.body, b.check_out_date + 1 + TIME '15:00'
    -- 指定資料來源：FROM (VALUES。
    FROM (VALUES
        
        ('01','201',4,'書桌夠大，晚上整理簡報很方便，採光明亮若多一個床頭插座會更好。'),
        ('02','203',5,'出差連續住三晚非常安靜，氣密窗隔音與閱讀燈亮度都讓人滿意。'),
        ('03','201',4,'單人空間設計俐落，浴室水壓充足，高速 Wi-Fi 開會完全不卡。'),
        ('04','203',3,'地點方便且價格實惠，靠近電梯口偶爾會聽見腳步聲。'),
        ('05','301',5,'窗邊沙發非常舒服，整排窗戶白天採光極好，兩個人喝茶聊天剛剛好。'),
        ('06','302',4,'房內整潔度很好，遮光簾效果佳，衣櫃空間夠放兩個大行李箱。'),
        ('07','301',5,'床墊軟硬適中睡得超好，自然光透進房間的感覺很舒服！'),
        ('08','302',4,'淋浴間乾濕分離做得不錯，空調風向也很柔和。'),
        ('09','301',5,'櫃檯服務親切，入住與退房流程快速，整體體驗極佳。'),
        ('10','401',5,'高樓層整面落地窗視野遼闊，高透光格局搭配景觀浴缸看夜景超療癒。'),
        ('11','402',4,'加大雙人床非常寬敞，落地窗旁的雙人休憩區適合晚上小酌放鬆。'),
        ('12','401',4,'夜景漂亮、雙層隔音很安靜，唯獨浴缸放水速度稍微偏慢。'),
        ('13','402',5,'紀念日入住非常驚喜，採光極佳完全像住在陽光玻璃屋一樣。'),
        ('14','401',4,'沙發很舒適，若能增加更多掛衣勾會更貼心。'),
        ('15','501',3,'四個人的行李都放得下，雙面採光很棒，但尖峰時段走廊聲音略明顯。'),
        ('16','502',4,'共享餐桌很實用，家人買宵夜回來聚在一起吃很方便。'),
        ('17','503',5,'帶長輩跟小孩都很滿意，兩張雙人床寬敞且清潔徹底。'),
        ('18','502',4,'收納櫃設計豐富，四個人住兩晚也不覺得擁擠。'),
        ('19','601',5,'270 度落地窗與私人露台視野無敵，兩間臥室讓全家人各自好好休息。'),
        ('20','601',5,'獨立客廳氣派又溫馨，高透光採光極致，夜景一覽無遺。'),
        ('21','601',4,'整體硬體維護得不錯，餐桌與沙發區很適合小型聚會。'),
        ('22','601',5,'服務細節無可挑剔，私人露台看城市燈光令人難忘。')
    -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS v(code, rnum, stars, body)。
    ) AS v(code, rnum, stars, body)
    -- 依後面的關聯條件連接資料表：JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'。
    JOIN guests g ON g.email = 'hb4-' || v.code || '@example.invalid'
    -- 依後面的關聯條件連接資料表：JOIN rooms r ON r.room_number = v.rnum。
    JOIN rooms r ON r.room_number = v.rnum
    -- 依後面的關聯條件連接資料表：JOIN reservations b ON b.guest_id = g.guest_id AND b.room_id = r.room_id。
    JOIN reservations b ON b.guest_id = g.guest_id AND b.room_id = r.room_id
    -- 只為已完成且已退房的訂單新增評價，刻意保留其他訂單供測試。
    WHERE b.status = 'Completed' AND b.check_out_date < CURRENT_DATE;
    -- 取得前一個 SQL 指令執行後的資訊：GET DIAGNOSTICS inserted_count = ROW_COUNT;。
    GET DIAGNOSTICS inserted_count = ROW_COUNT;
    -- 判斷程序執行條件，成立才執行對應區塊：IF inserted_count <> 22 THEN RAISE EXCEPTION '評價筆數異常：%', inserted_count; EN…。
    IF inserted_count <> 22 THEN RAISE EXCEPTION '評價筆數異常：%', inserted_count; END IF;
END;
$seed$;

-- 以上新增資料和檢查全部成功才提交。
COMMIT;
