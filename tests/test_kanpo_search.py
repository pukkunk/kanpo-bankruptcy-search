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
def test_real_pdf_vertical_pages(sample_pdfs, test_ini, tmp_path):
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
        test_ini,
        tmp_path,
        "OCR",
        {
            "中間データ出力": 0,
        },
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
