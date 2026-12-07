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


def test_edu_ini_does_not_change_original():
    original = ROOT / "kanpo_search_edu.ini"
    copied = ROOT / "testdata" / "ini" / "kanpo_search_edu.ini"
    assert original.read_bytes() == copied.read_bytes()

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
