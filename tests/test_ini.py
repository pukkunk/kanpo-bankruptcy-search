import configparser
from pathlib import Path

from conftest import make_ocr_ini


def test_tesseract_ini_switches_only_ocr_engine(test_ini, tmp_path):
    destination = make_ocr_ini(test_ini, tmp_path / "kanpo_search_edu_tesseract.ini", "tesseract")
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(destination, encoding="utf-8")
    assert parser.get("OCR", "ocr") == "tesseract"
    assert parser.get("官報", "skip_vertical") == "disable"
    assert parser.get("官報", "detect_word") == "教育職員免許状失効"
    assert parser.get("OCR", "中間データ出力") == "1"


def test_edu_ini_copy_is_valid_utf8(test_ini):
    text = test_ini.read_text(encoding="utf-8")
    assert "[官報]" in text and "[OCR]" in text and "教育職員免許状失効" in text
