from models import Listing
from services.scraper import _raw_to_listings


def test_maps_raw_dicts_to_listings():
    raw = [
        {"id": "1", "url": "https://rent.591.com.tw/1", "title": "套房",
         "price": "1.2萬", "address": "中正區-忠孝東路", "size": "8 坪"},
    ]
    listings = _raw_to_listings(raw)
    assert listings == [
        Listing(id="1", url="https://rent.591.com.tw/1", title="套房",
                price="1.2萬", address="中正區-忠孝東路", size="8 坪")
    ]


def test_deduplicates_by_id_keeping_first():
    raw = [
        {"id": "1", "url": "https://rent.591.com.tw/1", "title": "A"},
        {"id": "1", "url": "https://rent.591.com.tw/1", "title": "B"},
        {"id": "2", "url": "https://rent.591.com.tw/2", "title": "C"},
    ]
    listings = _raw_to_listings(raw)
    assert [x.id for x in listings] == ["1", "2"]
    assert listings[0].title == "A"


def test_missing_fields_use_defaults():
    raw = [{"id": "9", "url": "https://rent.591.com.tw/9"}]
    listing = _raw_to_listings(raw)[0]
    assert listing.title == "(無標題)"
    assert listing.size == "(未標示)"
    assert listing.image is None


def test_carries_image_url_from_raw():
    raw = [{"id": "5", "url": "https://rent.591.com.tw/5",
            "image": "https://img2.591.com.tw/house/x.jpg!510x400.jpg"}]
    listing = _raw_to_listings(raw)[0]
    assert listing.image == "https://img2.591.com.tw/house/x.jpg!510x400.jpg"


from services.scraper import _normalize_line_id


def test_normalize_returns_none_for_empty():
    assert _normalize_line_id(None) is None
    assert _normalize_line_id("   ") is None


def test_normalize_trims_whitespace():
    assert _normalize_line_id("  abc123  ") == "abc123"


def test_normalize_strips_label_before_colon():
    assert _normalize_line_id("LINE ID：shop99") == "shop99"
    assert _normalize_line_id("加賴: my_line") == "my_line"


def test_normalize_preserves_at_prefix_official_account():
    # spike 實測格式：擷取後為 "@search234"，@ 須保留（LINE 官方帳號）
    assert _normalize_line_id("@search234") == "@search234"
    assert _normalize_line_id("LINE ID :@search234") == "@search234"


def test_normalize_rejects_overlong_candidate():
    assert _normalize_line_id("x" * 51) is None


from services.scraper import _extract_line_id_from_text


def test_extract_line_id_spike_format_at_prefix():
    # rent.591.com.tw/21278432：「LINE ID :@search234」（冒號前有空格、@ 前綴）
    text = "仲介: 黃先生\n如未接聽請先加LINE\nLINE ID :@search234\n加LINE 請您留下"
    assert _extract_line_id_from_text(text) == "@search234"


def test_regression_extract_line_id_wrapped_in_fullwidth_brackets():
    # rent.591.com.tw/21265132：「LINE ID：【@RENCO】」——ID 被全形【】包住，舊正則會漏接
    text = "LINE聯絡\n打電話\n【透過官方LINE流程完成預約】\nLINE ID：【@RENCO】 \n⬆⬆要加上『@』喔"
    assert _extract_line_id_from_text(text) == "@RENCO"


def test_regression_extract_line_id_separated_label_and_phone_id():
    # rent.591.com.tw/21360072：「請加line聯絡  ID:0939065196」
    # line 與 ID 間隔著「聯絡」、ID 為電話號碼（無 @），舊正則要求 line 緊接 ID 故漏接
    text = "LINE聯絡\n打電話\n請加line聯絡  ID:0939065196\n24H警衛管理"
    assert _extract_line_id_from_text(text) == "0939065196"


def test_extract_line_id_lai_keyword_form():
    # 「加賴 abc_line」形式
    assert _extract_line_id_from_text("預約看屋 加賴：abc_line 謝謝") == "abc_line"


def test_extract_line_id_returns_none_when_absent():
    text = "仲介: 王先生\n電話 0912-345-678\n近捷運站，生活機能佳"
    assert _extract_line_id_from_text(text) is None


def test_extract_line_id_returns_none_for_empty():
    assert _extract_line_id_from_text("") is None
    assert _extract_line_id_from_text(None) is None
