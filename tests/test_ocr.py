import csv
from pathlib import Path
import subprocess
import sys

import pytest

import kanpo_search


@pytest.mark.integration
@pytest.mark.parametrize("engine", ["ndlocr-lite", "tesseract"])
def test_real_pdf_ocr(engine, sample_pdfs, ocr_ini_factory, tesseract_available, ndlocr_available, tmp_path):
    if engine == "tesseract" and not tesseract_available:
        pytest.skip("Tesseractまたは日本語言語データ jpn がインストールされていません")
    if engine == "ndlocr-lite" and not ndlocr_available:
        pytest.skip("ndlocr-lite がPATHにありません")

    pdf = sample_pdfs[0]
    ini_path = ocr_ini_factory(engine)
    output_dir = tmp_path / engine
    command = [sys.executable, str(Path(kanpo_search.__file__).resolve()), "-f", str(pdf), "-o", str(output_dir), "-c", str(ini_path), "-p", "13-22"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr

    log_path = output_dir / "kanpo_search_log.csv"
    assert log_path.is_file()
    with log_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1
    assert rows[0]["ファイル名"] == pdf.name
    assert rows[0]["結果"] == "OK"

    result_path = output_dir / f"{pdf.stem}_300dpi.txt"
    assert result_path.is_file()

    ocr_path = output_dir / f"{pdf.stem}_300dpi_ocr.txt"
    assert ocr_path.is_file(), result.stdout + "\n" + result.stderr
    assert ocr_path.stat().st_size > 0

    # 同一PDFを再実行した場合は既存OCR TXTを検出してSKIPする。
    rerun = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert rerun.returncode == 0, rerun.stdout + "\n" + rerun.stderr
    assert "SKIP" in rerun.stdout
