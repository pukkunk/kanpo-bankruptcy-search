from pathlib import Path
import subprocess
import sys
import pytest

import kanpo_search as search

ROOT = Path(__file__).resolve().parents[1]


def test_search_cli_help():
    result = subprocess.run([sys.executable, str(ROOT / "kanpo_search.py"), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    for option in ("--sourcepdf", "--sourcedir", "--output", "--config", "--pages"):
        assert option in result.stdout


def test_process_pdf_skips_when_output_exists(test_ini, tmp_path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")
    output = tmp_path / f"{pdf.stem}_300dpi.txt"
    output.write_text("既存結果", encoding="utf-8")
    status, detail = search.process_pdf(pdf, test_ini, None, None, tmp_path)
    assert status == "SKIP"
    assert detail == "保存済み"


def test_process_pdf_skips_when_ocr_text_exists(test_ini, tmp_path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")
    output = tmp_path / f"{pdf.stem}_300dpi_ocr.txt"
    output.write_text("既存OCR", encoding="utf-8")
    status, detail = search.process_pdf(pdf, test_ini, None, None, tmp_path)
    assert status == "SKIP"
    assert detail == "保存済み"


def test_edu_ini_values(test_ini):
    parser = search.read_ini(test_ini)
    assert parser.get("官報", "裁判所").strip().lower() == "none"
    assert parser.get("官報", "skip_vertical").strip().lower() == "disable"
    assert "教育職員免許状失効公告" in parser.get("官報", "公告")
    assert "教育職員免許状失効の取消公告" in parser.get("官報", "公告")


def test_edu_ini_does_not_change_original(test_ini, tmp_path):
    original = ROOT / "kanpo_search_edu.ini"
    before = original.read_bytes()

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "OCR",
        {"エッジ強調": 0},
    )

    value = search.read_ini(ini_path).get("OCR", "エッジ強調")
    assert int(value) == 0
    assert original.read_bytes() == before

@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_edu_search(sample_pdfs, test_ini, tmp_path):
    pdf = next(
        path for path in sample_pdfs
        if path.name == "20261207g00264full00010152.pdf"
    )

    status, detail = search.process_pdf(
        pdf,
        test_ini,
        None,
        "137",
        tmp_path,
    )

    assert status != "ERROR", detail


#INI設定を変更した一時ファイルを作成する
def create_test_ini(test_ini, tmp_path, section, settings):
    ini_path = tmp_path / test_ini.name
    ini_path.write_text(test_ini.read_text(encoding="utf-8"), encoding="utf-8")

    parser = search.read_ini(ini_path)

    for key, value in settings.items():
        parser.set(section, key, value)

    parser.save()

    return ini_path



# ページ範囲指定の正常系テスト
@pytest.mark.parametrize(
    "page_spec, total_pages, expected",
    [
        (None, 10, set(range(1, 11))),
        ("", 10, set(range(1, 11))),
        ("5", 10, {5}),
        ("2,5,8", 10, {2, 5, 8}),
        ("3-6", 10, {3, 4, 5, 6}),
        ("7-", 10, {7, 8, 9, 10}),
        ("-4", 10, {1, 2, 3, 4}),
        ("1-3,7,9-10", 10, {1, 2, 3, 7, 9, 10}),
        ("2,2,3", 10, {2, 3}),
        (" 2 - 4 , 7 ", 10, {2, 3, 4, 7}),
        ("1,,3,", 10, {1, 3}),
        ("10", 10, {10}),
        ("1", 10, {1}),
        ("1,3,5", 5, {1, 3, 5}),  #修正
        ("2-4", 5, {2, 3, 4}),  #修正
        ("3-", 5, {3, 4, 5}),  #修正
        ("-3", 5, {1, 2, 3}),  #修正
        ("1, 3-4, 5", 5, {1, 3, 4, 5}),  #修正
    ],
)
def test_parse_page_ranges_valid(page_spec, total_pages, expected):
    assert search.parse_page_ranges(page_spec, total_pages) == expected


# ページ範囲指定の異常系テスト
@pytest.mark.parametrize(
    "page_spec, total_pages",
    [
        ("0", 10),
        ("11", 10),
        ("0-3", 10),
        ("3-11", 10),
        ("8-3", 10),
        ("-0", 10),
        ("11-", 10),
        ("abc", 10),
        ("1-abc", 10),
        ("abc-5", 10),
        ("-", 10),
        ("0", 5),
        ("6", 5),
        ("0-2", 5),
        ("3-2", 5),
        ("1-6", 5),
        ("abc", 5),
        ("1-abc", 5),
        ("-0", 5),
    ],
)
def test_parse_page_ranges_invalid(page_spec, total_pages):
    with pytest.raises(ValueError):
        search.parse_page_ranges(page_spec, total_pages)


#エッジ強調レベル0の実PDFテスト
@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_edu_search_edge0(sample_pdfs, test_ini, tmp_path):
    pdf = next(
        path for path in sample_pdfs
        if path.name == "20261207g00264full00010152.pdf"
    )

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "OCR",
        {
            "エッジ強調": 0,
            "edge1": "1.0,100,0",
            "edge2": "2.0,250,0",
            "edge3": "3.0,500,0",
            "中間データ出力": 1,
        },
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        "137",
        tmp_path,
    )

    assert status != "ERROR", detail


#エッジ強調レベル1の実PDFテスト
@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_edu_search_edge1(sample_pdfs, test_ini, tmp_path):
    pdf = next(
        path for path in sample_pdfs
        if path.name == "20261207g00264full00010152.pdf"
    )

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "OCR",
        {
            "エッジ強調": 1,
            "edge1": "1.0,100,0",
            "edge2": "2.0,250,0",
            "edge3": "3.0,500,0",
            "中間データ出力": 1,
        },
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        "137",
        tmp_path,
    )

    assert status != "ERROR", detail


#エッジ強調レベル2の実PDFテスト
@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_edu_search_edge2(sample_pdfs, test_ini, tmp_path):
    pdf = next(
        path for path in sample_pdfs
        if path.name == "20261207g00264full00010152.pdf"
    )

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "OCR",
        {
            "エッジ強調": 2,
            "edge1": "1.0,100,0",
            "edge2": "2.0,250,0",
            "edge3": "3.0,500,0",
            "中間データ出力": 1,
        },
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        "137",
        tmp_path,
    )

    assert status != "ERROR", detail


@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_edu_search_resolution400(sample_pdfs, test_ini, tmp_path):
    pdf = next(
        path for path in sample_pdfs
        if path.name == "20261207g00264full00010152.pdf"
    )

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "OCR",
        {
            "解像度": 400,
            "エッジ強調": 0,
            "edge1": "1.0,100,0",
            "edge2": "2.0,200,0",
            "edge3": "3.0,400,0",
            "中間データ出力": 1,
        },
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        "137",
        tmp_path,
    )

    assert status != "ERROR", detail


#skip_vertical=disableで縦書きページを処理する実PDFテスト
@pytest.mark.integration
@pytest.mark.network
def test_real_pdf_vertical_pages(test_ini, tmp_path):
    pdf = ROOT / "testdata" / "pdf" / "20261201h01839full00010032.pdf"
    assert pdf.exists(), f"テスト対象PDFが見つかりません: {pdf}"

    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "官報",
        {
            "skip_vertical": "disable",
        },
    )

    ini_path = create_test_ini(
        ini_path,
        tmp_path,
        "OCR",
        {"中間データ出力": 0},
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        "8-22",
        tmp_path,
    )

    assert status != "ERROR", detail

#ワイルドカード検索のテスト
@pytest.mark.parametrize(
    "text, patterns, expected",
    [
        ("大阪地方裁判所", ["*地方裁判所*"], True),
        ("  大阪地方裁判所  ", ["*地方裁判所*"], True),
        ("大阪家庭裁判所", ["*地方裁判所*"], False),
        ("大阪地方裁判所", ["東京地方裁判所"], False),
        ("大阪地方裁判所", [], False),
    ],
)
def test_wildcard_match(text, patterns, expected):
    assert search.wildcard_match(text, patterns) is expected


#裁判所名抽出のテスト
@pytest.mark.parametrize(
    "text, expected",
    [
        ("大阪地方裁判所\n東京地方裁判所", "大阪地方裁判所"),
        ("公告本文\n  大阪家庭裁判所  \nその他", "大阪家庭裁判所"),
        ("公告本文\n東京高等裁判所", ""),
        ("", ""),
    ],
)
def test_extract_court(text, expected):
    assert search.extract_court(text) == expected


#裁判所一致判定のテスト
@pytest.mark.parametrize(
    "text, patterns, expected",
    [
        ("大阪地方裁判所\n公告本文", ["*地方裁判所*"], (True, "大阪地方裁判所")),
        (
            "東京地方裁判所\n大阪地方裁判所",
            ["*大阪地方裁判所*"],
            (True, "大阪地方裁判所"),
        ),
        (
            "大阪地方\n裁判所",
            ["*大阪地方裁判所*"],
            (True, ""),
        ),
        ("東京地方裁判所", ["*大阪地方裁判所*"], (False, "")),
        ("公告本文のみ", ["*地方裁判所*"], (False, "")),
        ("公告本文のみ", [], (False, "")),
    ],
)
def test_court_matches(text, patterns, expected):
    assert search.court_matches(text, patterns) == expected


# エッジ強調の正常系テスト
def test_preprocess_image_level0():
    image = search.Image.new("RGB", (10, 10), "white")

    result = search.preprocess_image(image, level=0)

    # レベル0では元画像をそのまま返す
    assert result is image


@pytest.mark.parametrize(
    "level, settings",
    [
        (1, {1: (1.0, 100.0, 0.0)}),
        (2, {2: (2.0, 150.0, 0.0)}),
        (3, {3: (3.0, 200.0, 0.0)}),
    ],
)
def test_preprocess_image_edge_levels(level, settings):
    image = search.Image.new("RGB", (10, 10), "white")

    result = search.preprocess_image(
        image,
        level=level,
        settings=settings,
    )

    assert result.mode == "L"
    assert result.size == (10, 10)


# エッジ強調の異常系テスト
@pytest.mark.parametrize(
    "level",
    [-1, 4, 1.0, "1", None, True],
)
def test_preprocess_image_invalid_level(level):
    image = search.Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError):
        search.preprocess_image(image, level=level)

def test_preprocess_image_missing_settings():
    image = search.Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError):
        search.preprocess_image(image, level=1)


def test_preprocess_image_missing_level_settings():
    image = search.Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError):
        search.preprocess_image(image, level=2, settings={1: (1.0, 100.0, 0.0)})


@pytest.mark.parametrize(
    "params",
    [
        None,
        (1.0, 100.0),
        (1.0, 100.0, 0.0, 10.0),
        "1.0,100,0",
        (0.0, 100.0, 0.0),
        (10.1, 100.0, 0.0),
        (1.0, -1.0, 0.0),
        (1.0, 501.0, 0.0),
        (1.0, 100.5, 0.0),
        (1.0, 100.0, -1.0),
        (1.0, 100.0, 256.0),
        (float("nan"), 100.0, 0.0),
    ],
)
def test_preprocess_image_invalid_params(params):
    image = search.Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError):
        search.preprocess_image(
            image,
            level=1,
            settings={1: params},
        )



# エッジ強調設定値の正常系テスト
@pytest.mark.parametrize(
    "value, expected",
    [
        ("1.0,100,0", (1.0, 100, 0)),
        ("2.0,150,10", (2.0, 150, 10)),
        ("0.1,0,0", (0.1, 0, 0)),
        ("10.0,500,255", (10.0, 500, 255)),
        (" 1.5 , 200 , 128 ", (1.5, 200, 128)),
    ],
)
def test_parse_edge_params_valid(value, expected):
    assert search.parse_edge_params(value, "edge1") == expected


# エッジ強調設定値の異常系テスト
@pytest.mark.parametrize(
    "value",
    [
        "",
        "1.0,100",
        "1.0,100,0,10",
        "1.0,,0",
        "abc,100,0",
        "1.0,abc,0",
        "1.0,100,abc",
        "0.0,100,0",
        "10.1,100,0",
        "1.0,-1,0",
        "1.0,501,0",
        "1.0,100,-1",
        "1.0,100,256",
        "1.0,100.5,0",
        "1.0,100,0.5",
        "nan,100,0",
        "inf,100,0",
    ],
)
def test_parse_edge_params_invalid(value):
    with pytest.raises(ValueError):
        search.parse_edge_params(value, "edge1")


# process_pdf() のINI設定値異常系テスト用デフォルト設定
PROCESS_PDF_DEFAULTS = {
    ("官報", "裁判所"): "*地方裁判所*",
    ("官報", "公告"): "破産手続開始",
    ("官報", "skip_vertical"): "enable",
    ("官報", "段組数"): 4,
    ("官報", "あいまい検索"): 1,
    ("官報", "あいまい検索一致率"): 90,
    ("OCR", "実行ファイル"): "",
    ("OCR", "言語"): "jpn",
    ("OCR", "PSM"): 6,
    ("OCR", "解像度"): 300,
    ("OCR", "det_conf_threshold"): 0.3,
    ("OCR", "det_score_threshold"): 0.2,
    ("OCR", "det_iou_threshold"): 0.2,
    ("OCR", "エッジ強調"): 0,
    ("OCR", "edge1"): "1.0,100,0",
    ("OCR", "edge2"): "2.0,150,0",
    ("OCR", "edge3"): "3.0,200,0",
    ("OCR", "中間データ出力"): 0,
    ("OCR", "device"): "cpu",
    ("OCR", "ocr"): "ndlocr-lite",
    ("出力", "文字コード"): "utf-8",
    #縦書き継続ページ数のデフォルト値
    ("官報", "vertical_continue_pages"): 0,
}


# テスト用INIクラス
class FakeProcessIni:
    def __init__(self, overrides=None):
        self.values = {**PROCESS_PDF_DEFAULTS, **(overrides or {})}

    def get(self, section, key):
        return self.values[(section, key)]


# process_pdf() の設定値異常系テスト
@pytest.mark.parametrize(
    "overrides, expected_message",
    [
        ({("官報", "skip_vertical"): "invalid"},
         "skip_vertical"),
        ({("OCR", "det_conf_threshold"): -0.1},
         "det_conf_threshold"),
        ({("OCR", "det_conf_threshold"): 1.1},
         "det_conf_threshold"),
        ({("OCR", "det_conf_threshold"): float("nan")},
         "det_conf_threshold"),
        ({("OCR", "det_score_threshold"): -0.1},
         "det_score_threshold"),
        ({("OCR", "det_iou_threshold"): 1.1},
         "det_iou_threshold"),
        ({("OCR", "edge1"): "invalid"},
         "edge1"),
        ({("OCR", "エッジ強調"): 4},
         "エッジ強調"),
        ({("OCR", "device"): "invalid"},
         "device"),
        ({("官報", "あいまい検索"): 2},
         "あいまい検索"),
        ({("官報", "あいまい検索一致率"): 101},
         "あいまい検索一致率"),
        ({("OCR", "ocr"): "invalid"},
         "ocr"),
        ({("官報", "段組数"): 0},
         "段組数"),
        ({("OCR", "中間データ出力"): 2},
         "中間データ出力"),
        #縦書き継続ページ数に負数は指定できない
        ({("官報", "vertical_continue_pages"): -1}, "vertical_continue_pages"),
    ],
)
def test_process_pdf_invalid_settings(
    tmp_path, monkeypatch, overrides, expected_message
):
    # INI読み込みをモックする
    monkeypatch.setattr(
        search,
        "read_ini",
        lambda path: FakeProcessIni(overrides),
    )

    #NDL OCR-Liteの一括処理をモックする
    monkeypatch.setattr(
        search,
        "run_ndlocr_lite_batch",
        lambda *args, **kwargs: [""] * len(args[3]),
    )

    # OCR実行ファイルの検索をモックする
    monkeypatch.setattr(
        search, "find_ndlocr_lite", lambda path: "fake-ndlocr-lite"
    )
    monkeypatch.setattr(
        search, "find_tesseract", lambda path: "fake-tesseract"
    )

    with pytest.raises(ValueError, match=expected_message):
        search.process_pdf(
            tmp_path / "sample.pdf",
            tmp_path / "dummy.ini",
            None,
            output_dir=tmp_path / "out",
        )


#指定ページの判定テスト
@pytest.mark.parametrize(
    ("page_no", "page_spec", "expected"),
    [
        (1, None, True),
        (3, "", True),
        (3, "3", True),
        (2, "1,2,5", True),
        (3, "2-4", True),
        (5, "3-", True),
        (2, "-3", True),
        (5, "1-3", False),
        (1, "2-", False),
        (4, "-3", False),
        (3, "1,,5", False),
    ],
)
def test_is_page_selected(page_no, page_spec, expected):
    assert search.is_page_selected(
        page_no, page_spec, 5
    ) is expected


#あいまい見出し検索のテスト
@pytest.mark.parametrize(
    ("text", "heading", "threshold", "expected"),
    [
        ("破産手続開始", "破産手続開始", 90, True),
        ("破産手続開姶", "破産手続開始", 80, True),
        ("全く異なる文字列", "破産手続開始", 90, False),
        ("", "破産手続開始", 90, False),
        ("破産手続開始", "", 90, False),
        ("", "", 90, False),
        ("破産手続開始及び免責", "破産手続開始", 90, False),
    ],
)
def test_fuzzy_heading_match(text, heading, threshold, expected):
    assert search.fuzzy_heading_match(
        text, heading, threshold
    ) is expected


#画像前処理レベル1～3のテスト
@pytest.mark.parametrize("level", [1, 2, 3])
def test_preprocess_image_levels(level):
    from PIL import Image

    image = Image.new("RGB", (10, 10), "white")
    settings = {
        1: (1.0, 100, 0),
        2: (2.0, 250, 0),
        3: (3.0, 500, 0),
    }

    result = search.preprocess_image(
        image, level=level, settings=settings
    )

    assert result.size == image.size
    assert result.mode == "L"
    assert result is not image


#画像前処理の設定不足
@pytest.mark.parametrize(
    ("settings", "level"),
    [
        (None, 1),
        ({}, 1),
        ([], 1),
        ({1: [1.0, 100]}, 1),
        ({1: [1.0, 100, 0, 1]}, 1),
        ({1: "invalid"}, 1),
    ],
)
def test_preprocess_image_invalid_settings(settings, level):
    from PIL import Image

    image = Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError):
        search.preprocess_image(
            image, level=level, settings=settings
        )


#画像前処理のパラメータ範囲チェック
@pytest.mark.parametrize(
    ("params", "message"),
    [
        ((0.0, 100, 0), "radius"),
        ((10.1, 100, 0), "radius"),
        ((1.0, 501, 0), "percent"),
        ((1.0, -1, 0), "percent"),
        ((1.0, 100, 256), "threshold"),
        ((1.0, 100, -1), "threshold"),
        ((1.0, 100.5, 0), "percent"),
        ((1.0, 100, 0.5), "threshold"),
        ((1.0, float("inf"), 0), "有限"),
    ],
)
def test_preprocess_image_invalid_parameters(params, message):
    from PIL import Image

    image = Image.new("RGB", (10, 10), "white")

    with pytest.raises(ValueError, match=message):
        search.preprocess_image(
            image, level=1, settings={1: params}
        )


#Tesseractのバージョン取得成功
def test_get_ocr_version_tesseract(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        search,
        "find_tesseract",
        lambda executable: Path("tesseract.exe"),
    )

    monkeypatch.setattr(
        search.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout="tesseract 5.4.1\nleptonica-1.84.1",
            stderr="",
        ),
    )

    assert search.get_ocr_version(
        "tesseract", "tesseract.exe"
    ) == "5.4.1"


#Tesseractの標準エラーからバージョン取得
def test_get_ocr_version_tesseract_stderr(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        search,
        "find_tesseract",
        lambda executable: Path("tesseract.exe"),
    )

    monkeypatch.setattr(
        search.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout="",
            stderr="tesseract 5.3.0",
        ),
    )

    assert search.get_ocr_version(
        "tesseract", "tesseract.exe"
    ) == "5.3.0"


#NDL OCR-Liteのバージョン取得成功
def test_get_ocr_version_ndlocr(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        search.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=(
                "other-tool v1.0\n"
                "ndlocr-lite v2.0.0\n"
            ),
            stderr="",
        ),
    )

    assert search.get_ocr_version(
        "ndlocr-lite", None
    ) == "2.0.0"


#OCRバージョン取得失敗
@pytest.mark.parametrize(
    ("ocr", "returncode", "stdout", "stderr"),
    [
        ("tesseract", 1, "", "error"),
        ("tesseract", 0, "", ""),
        ("ndlocr-lite", 1, "", "error"),
        ("ndlocr-lite", 0, "other-tool v1.0", ""),
    ],
)
def test_get_ocr_version_failed(
    monkeypatch, ocr, returncode, stdout, stderr
):
    from types import SimpleNamespace

    monkeypatch.setattr(
        search,
        "find_tesseract",
        lambda executable: Path("tesseract.exe"),
    )

    monkeypatch.setattr(
        search.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        ),
    )

    assert search.get_ocr_version(
        ocr, "tesseract.exe"
    ) == "取得失敗"


#OCRバージョン取得時の例外
@pytest.mark.parametrize(
    "exception",
    [
        OSError("実行ファイルが見つかりません"),
        subprocess.TimeoutExpired("uv", 10),
    ],
)
def test_get_ocr_version_exception(monkeypatch, exception):
    def raise_exception(*args, **kwargs):
        raise exception

    monkeypatch.setattr(
        search.subprocess,
        "run",
        raise_exception,
    )

    assert search.get_ocr_version(
        "ndlocr-lite", None
    ) == "取得失敗"


#INIファイルパスの生成
def test_get_inifile(monkeypatch, tmp_path):
    monkeypatch.setattr(
        search,
        "SCR_PATH",
        tmp_path / "search.py",
    )
    monkeypatch.setattr(
        search,
        "BASE_FOLDER",
        tmp_path,
    )

    assert search.get_inifile() == (
        tmp_path / "search.ini"
    )


#インストール済みパッケージのバージョン取得
def test_get_package_version(monkeypatch):
    monkeypatch.setattr(
        search,
        "package_version",
        lambda name: "1.2.3",
    )
    assert search.get_package_version("sample") == "1.2.3"


#未インストールパッケージのバージョン取得
def test_get_package_version_not_found(monkeypatch):
    def raise_not_found(name):
        raise search.PackageNotFoundError(name)

    monkeypatch.setattr(search, "package_version", raise_not_found)

    assert search.get_package_version("missing-package") == "不明"


#デフォルトINIの作成
def test_create_default_ini(tmp_path):
    ini_path = tmp_path / "subdir" / "kanpo_search.ini"

    search.create_default_ini(ini_path)

    assert ini_path.exists()
    content = ini_path.read_text(encoding="utf-8")
    assert "[官報]" in content
    assert "[OCR]" in content
    assert "[出力]" in content
    assert "裁判所=*地方裁判所*" in content
    assert "ocr=ndlocr-lite" in content


#デフォルトINIの設定内容
def test_create_default_ini_readable(tmp_path):
    ini_path = tmp_path / "kanpo_search.ini"

    search.create_default_ini(ini_path)
    parser = search.read_ini(ini_path)

    assert parser.get("官報", "裁判所") == "*地方裁判所*"
    assert int(parser.get("官報", "段組数")) == 4
    assert parser.get("OCR", "ocr") == "ndlocr-lite"


#Tesseractの指定パスを優先
def test_find_tesseract_configured_path(tmp_path, monkeypatch):
    exe = tmp_path / "tesseract.exe"
    exe.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: None,
    )

    assert search.find_tesseract(str(exe)) == str(exe)


#TesseractをPATHから検索
def test_find_tesseract_from_path(monkeypatch):
    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: "C:/tools/tesseract.exe",
    )

    assert search.find_tesseract("") == "C:/tools/tesseract.exe"


#Tesseractが見つからない場合
def test_find_tesseract_not_found(monkeypatch):
    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: None,
    )
    monkeypatch.setattr(
        search.Path,
        "exists",
        lambda self: False,
    )

    with pytest.raises(FileNotFoundError, match="Tesseract OCR"):
        search.find_tesseract("")


#ndlocr-liteの指定パスを優先
def test_find_ndlocr_lite_configured_path(tmp_path, monkeypatch):
    exe = tmp_path / "ndlocr-lite.exe"
    exe.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: None,
    )

    assert search.find_ndlocr_lite(str(exe)) == str(exe)


#ndlocr-liteをPATHから検索
def test_find_ndlocr_lite_from_path(monkeypatch):
    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: "C:/tools/ndlocr-lite.exe",
    )

    assert search.find_ndlocr_lite("") == "C:/tools/ndlocr-lite.exe"


#ndlocr-liteが見つからない場合
def test_find_ndlocr_lite_not_found(monkeypatch):
    monkeypatch.setattr(
        search.shutil,
        "which",
        lambda name: None,
    )
    monkeypatch.setattr(
        search.Path,
        "exists",
        lambda self: False,
    )

    with pytest.raises(FileNotFoundError, match="ndlocr-lite"):
        search.find_ndlocr_lite("")


#Tesseractの正常実行
def test_run_tesseract_success(monkeypatch):
    def mock_run(*args, **kwargs):
        return type(
            "Result",
            (),
            {"returncode": 0, "stdout": "OCR結果", "stderr": ""},
        )()

    monkeypatch.setattr(search.subprocess, "run", mock_run)

    result = search.run_tesseract(
        "tesseract.exe",
        "sample.png",
        "jpn",
        6,
    )

    assert result == "OCR結果"


#Tesseractの実行失敗
def test_run_tesseract_failure(monkeypatch):
    def mock_run(*args, **kwargs):
        return type(
            "Result",
            (),
            {"returncode": 1, "stdout": "", "stderr": "OCR error"},
        )()

    monkeypatch.setattr(search.subprocess, "run", mock_run)

    with pytest.raises(RuntimeError, match="OCR error"):
        search.run_tesseract(
            "tesseract.exe",
            "sample.png",
            "jpn",
            6,
        )


#OCRテキストの改行・末尾空白の正規化
@pytest.mark.parametrize(
    "source, expected",
    [
        ("ABC\r\nDEF\r\n", "ABC\nDEF"),
        ("ABC\rDEF\r", "ABC\nDEF"),
        (" ABC  \n DEF   ", "ABC\n DEF"),
        ("", ""),
    ],
)
def test_normalize_text(source, expected):
    assert search.normalize_text(source) == expected


#見出し行の完全一致
def test_heading_line_matches_exact():
    assert search.heading_line_matches(
        "破産手続開始",
        "破産手続開始",
    )


#見出しの後ろに段番号が付く場合
@pytest.mark.parametrize(
    "suffix",
    ["1", "１２", "|", "：", "i"],
)
def test_heading_line_matches_suffix(suffix):
    assert search.heading_line_matches(
        "破産手続開始" + suffix,
        "破産手続開始",
    )


#見出しの不一致
def test_heading_line_matches_not_match():
    assert not search.heading_line_matches(
        "破産手続廃止",
        "破産手続開始",
    )


#あいまい検索による見出し判定
def test_heading_line_matches_fuzzy():
    assert search.heading_line_matches(
        "破産手続開姶",
        "破産手続開始",
        fuzzy_search=True,
        threshold_percent=80,
    )



# main() の正常終了テスト
def test_main_success(test_ini, tmp_path, monkeypatch):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    output_dir = tmp_path / "output"

    # PDF処理をモックする
    calls = []

    def mock_process_pdf(*args):
        calls.append(args)
        return "OK", "正常終了"

    monkeypatch.setattr(
        search,
        "process_pdf",
        mock_process_pdf,
    )

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 0
    assert len(calls) == 1
    assert calls[0][0] == pdf
    assert (output_dir / "kanpo_search_log.csv").exists()


# main() のPDF処理失敗テスト
def test_main_process_pdf_failure(test_ini, tmp_path, monkeypatch):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    output_dir = tmp_path / "output"

    # PDF処理がNGを返すようにする
    def mock_process_pdf(*args):
        return "NG", "テスト用エラー"

    monkeypatch.setattr(
        search,
        "process_pdf",
        mock_process_pdf,
    )

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 1
    assert (output_dir / "kanpo_search_log.csv").exists()


# main() のPDF処理例外テスト
def test_main_process_pdf_exception(test_ini, tmp_path, monkeypatch):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    output_dir = tmp_path / "output"

    # PDF処理で例外を発生させる
    def mock_process_pdf(*args):
        raise RuntimeError("テスト用例外")

    monkeypatch.setattr(
        search,
        "process_pdf",
        mock_process_pdf,
    )

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 1
    assert (output_dir / "kanpo_search_log.csv").exists()

    # CSVに例外内容が記録されていることを確認
    csv_text = (output_dir / "kanpo_search_log.csv").read_text(
        encoding="utf-8-sig"
    )
    assert "テスト用例外" in csv_text


# main() の入力PDF不存在テスト
def test_main_pdf_not_found(test_ini, tmp_path):
    pdf = tmp_path / "not_found.pdf"
    output_dir = tmp_path / "output"

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 1
    assert (output_dir / "kanpo_search_log.csv").exists()

    csv_text = (output_dir / "kanpo_search_log.csv").read_text(
        encoding="utf-8-sig"
    )
    assert "not_found.pdf" in csv_text


# main() の入力フォルダにPDFがない場合のテスト
def test_main_empty_source_dir(test_ini, tmp_path):
    source_dir = tmp_path / "empty"
    source_dir.mkdir()

    output_dir = tmp_path / "output"

    result = search.main([
        "-s", str(source_dir),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 1


# main() の出力フォルダ作成失敗テスト
def test_main_output_dir_error(test_ini, tmp_path, monkeypatch):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    output_dir = tmp_path / "output"

    # Path.mkdir() でエラーを発生させる
    def mock_mkdir(self, *args, **kwargs):
        raise OSError("テスト用フォルダ作成エラー")

    monkeypatch.setattr(Path, "mkdir", mock_mkdir)

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    assert result == 1


# main() の指定INIファイル不存在テスト
def test_main_config_not_found(tmp_path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    config = tmp_path / "not_found.ini"
    output_dir = tmp_path / "output"

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
        "-c", str(config),
    ])

    assert result == 1



def test_main_default_ini_create_error(tmp_path, monkeypatch, capsys):
    ini_path = tmp_path / "default.ini"
    pdf = tmp_path / "dummy.pdf"
    output_dir = tmp_path / "output"

    # デフォルトINIの保存先を一時フォルダに変更
    monkeypatch.setattr(
        search, "get_inifile", lambda: ini_path
    )

    # INI作成時にOSErrorを発生させる
    def mock_create_default_ini(path):
        raise OSError("Permission denied")

    monkeypatch.setattr(
        search, "create_default_ini", mock_create_default_ini
    )

    result = search.main([
        "-f", str(pdf),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == search.NG_VAL
    assert "INIファイルの作成に失敗しました" in captured.out
    assert "Permission denied" in captured.out



# main() の入力フォルダ不存在テスト
def test_main_source_dir_not_found(test_ini, tmp_path, capsys):
    source_dir = tmp_path / "not_found"
    output_dir = tmp_path / "output"

    result = search.main([
        "-s", str(source_dir),
        "-o", str(output_dir),
        "-c", str(test_ini),
    ])

    captured = capsys.readouterr()

    assert result == search.NG_VAL
    assert "入力フォルダが見つかりません" in captured.out
    assert str(source_dir.resolve()) in captured.out

# 縦書き継続ページ数テスト用のPDFモック
class FakeVerticalPage:
    def __init__(self, is_vertical):
        self.is_vertical = is_vertical
        self.render_called = False
        self.closed = False

    def get_size(self):
        if self.is_vertical:
            return 80, 100
        return 100, 80

    def get_rotation(self):
        return 0

    def render(self, scale):
        from PIL import Image

        self.render_called = True

        if self.is_vertical:
            image = Image.new("RGB", (80, 100), "white")
        else:
            image = Image.new("RGB", (100, 80), "white")

        return FakeVerticalRender(image)

    def close(self):
        self.closed = True


# PDFページの描画結果を再現
class FakeVerticalRender:
    def __init__(self, image):
        self.image = image

    def to_pil(self):
        return self.image


# PDFドキュメントを再現
class FakeVerticalDocument:
    def __init__(self, page_directions):
        self.pages = [
            FakeVerticalPage(is_vertical)
            for is_vertical in page_directions
        ]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def __len__(self):
        return len(self.pages)

    def __getitem__(self, index):
        return self.pages[index]


# 縦書き継続処理のテストケース
@pytest.mark.parametrize(
    (
        "skip_vertical",
        "vertical_continue_pages",
        "page_directions",
        "expected_pages",
    ),
    [
        # 横→縦→縦：追加処理0ページ
        ("enable", 0, [False, True, True], [1]),

        # vertical_continue_pages=0：縦書きページは継続処理しない
        ("enable", 0, [False, True, True, True], [1]),

        # 横→縦→縦：追加処理1ページ
        ("enable", 1, [False, True, True], [1, 2]),

        # 横→縦→縦→縦：追加処理2ページ
        ("enable", 2, [False, True, True, True], [1, 2, 3]),

        # 横→縦→横→縦→縦：横向きに戻ると再設定
        ("enable", 1, [False, True, False, True, True], [1, 2, 3, 4]),

        # 最初から縦向き：最初の横向き検出前は処理
        ("enable", 0, [True, True], [1, 2]),

        # 縦書きスキップ無効：すべて処理
        ("disable", 0, [False, True, True], [1, 2, 3]),

        # 継続数を使い切った後、横向きが2ページ続く
        # 2ページ目の横向きで継続数が再設定される
        (
            "enable", 1,
            [False, True, True, False, False, True, True],
            [1, 2, 4, 5, 6],
        ),

        # 継続数2ページ：途中で上限を超えた後、横向きに戻る
        (
            "enable", 2,
            [False, True, True, True, False, True, True],
            [1, 2, 3, 5, 6, 7],
        ),
    ],
)
def test_vertical_continue_pages(
    test_ini,
    tmp_path,
    monkeypatch,
    skip_vertical,
    vertical_continue_pages,
    page_directions,
    expected_pages,
):
    pdf = tmp_path / "vertical_test.pdf"
    pdf.write_bytes(b"%PDF-dummy")

    # INI設定を変更
    ini_path = create_test_ini(
        test_ini,
        tmp_path,
        "官報",
        {
            "skip_vertical": skip_vertical,
            "vertical_continue_pages": vertical_continue_pages,
            "裁判所": "none",
        },
    )

    # OCR方式も明示的にTesseractに固定
    parser = search.read_ini(ini_path)
    parser.set("OCR", "ocr", "tesseract")
    parser.set("OCR", "実行ファイル", "fake-tesseract")
    parser.set("OCR", "中間データ出力", 0)
    parser.save()

    # テスト用PDFドキュメント
    fake_document = FakeVerticalDocument(page_directions)

    monkeypatch.setattr(
        search.pdfium,
        "PdfDocument",
        lambda path: fake_document,
    )

    output_dir = tmp_path / "output"
    output_dir.mkdir()

    # OCR実行ファイルの検索をモック
    monkeypatch.setattr(
        search,
        "find_tesseract",
        lambda path: "fake-tesseract",
    )

    # OCRに渡されたページ番号を記録
    ocr_pages = []

    def mock_run_tesseract(executable, image_path, language, psm):
        image_name = Path(image_path).name
        page_no = int(image_name.split("_p")[1].split("_")[0])
        ocr_pages.append(page_no)
        return ""

    monkeypatch.setattr(
        search,
        "run_tesseract",
        mock_run_tesseract,
    )

    # 本文領域の検出をモック
    monkeypatch.setattr(
        search,
        "detect_body_vertical_bounds",
        lambda image, columns: (0, image.height),
    )

    monkeypatch.setattr(
        search,
        "detect_body_horizontal_bounds",
        lambda image, columns: (0, image.width),
    )

    # 画像前処理はそのまま返す
    monkeypatch.setattr(
        search,
        "preprocess_image",
        lambda image, *args, **kwargs: image,
    )

    status, detail = search.process_pdf(
        pdf,
        ini_path,
        None,
        None,
        output_dir,
    )

    assert status == "OK", detail

    # PDFの描画対象ページを確認
    actual_rendered_pages = [
        page_no
        for page_no, page in enumerate(
            fake_document.pages,
            start=1,
        )
        if page.render_called
    ]

    assert actual_rendered_pages == expected_pages

    # OCR実行対象ページも確認
    actual_ocr_pages = sorted(set(ocr_pages))
    assert actual_ocr_pages == expected_pages

    # 1ページにつき4段をOCRしていることを確認
    assert len(ocr_pages) == len(expected_pages) * 4

    # 取得したページはすべてcloseされていること
    assert all(
        page.closed
        for page in fake_document.pages
    )
