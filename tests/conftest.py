"""pytest共通fixture。実PDFは必要時に公式配布元のGitHubから取得する。"""
from __future__ import annotations

import kanpo_search
import configparser
import shutil
import subprocess
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "testdata" / "pdf"
INI_DIR = ROOT / "testdata" / "ini"
PDF_NAMES = (
    "20261201g00260full00010160.pdf",
    "20261201h01839full00010032.pdf",
    "20261207g00264full00010152.pdf",
    "20261207h01843full00010032.pdf",
    "20261225g00281full00010064.pdf",
)
OWNER = "kanpo-downloader"
HEADERS = {"User-Agent": "kanpo-bankruptcy-search-pytest/1.0"}


def _download_pdf(filename: str, destination: Path) -> Path:
    """年度リポジトリのツリーから実ファイルのパスを調べてダウンロードする。"""
    year = filename[:4]
    repo = f"kanpo-{year}"
    api_url = f"https://api.github.com/repos/{OWNER}/{repo}/git/trees/main?recursive=1"
    response = requests.get(api_url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    tree = response.json().get("tree", [])
    matches = [item for item in tree if item.get("type") == "blob" and Path(item.get("path", "")).name == filename]
    if len(matches) != 1:
        raise RuntimeError(f"{filename}: GitHub上のファイルを一意に特定できません（{len(matches)}件）")

    from urllib.parse import quote
    relative_path = matches[0]["path"]
    url = f"https://raw.githubusercontent.com/{OWNER}/{repo}/main/{quote(relative_path, safe='/')}"
    pdf_response = requests.get(url, headers=HEADERS, timeout=180)
    pdf_response.raise_for_status()
    content = pdf_response.content
    if not content.startswith(b"%PDF-"):
        raise RuntimeError(f"{filename}: PDFヘッダーがありません。HTML等を取得した可能性があります")
    expected_size = matches[0].get("size", 0)
    if expected_size and len(content) != expected_size:
        raise RuntimeError(f"{filename}: サイズ不一致（取得={len(content)}, 期待={expected_size}）")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.write_bytes(content)
    temporary.replace(destination)
    return destination


@pytest.fixture(scope="session")
def sample_pdfs() -> list[Path]:
    """4件の指定PDFを用意。正常な既存PDFは再利用する。"""
    paths = []
    for name in PDF_NAMES:
        path = PDF_DIR / name
        valid = path.is_file() and path.stat().st_size > 5 and path.read_bytes()[:5] == b"%PDF-"
        if not valid:
            _download_pdf(name, path)
        paths.append(path)
    return paths


@pytest.fixture(scope="session")
def test_ini(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """教育職員免許状用INIを一時領域へ複製する（原本を変更しない）。"""
    path = tmp_path_factory.mktemp("ini") / "kanpo_search_edu.ini"
    shutil.copy2(INI_DIR / "kanpo_search_edu.ini", path)
    return path


def make_ocr_ini(source: Path, destination: Path, engine: str) -> Path:
    """INIの[OCR]だけを指定エンジンに変更する。"""
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(source, encoding="utf-8")
    if not parser.has_section("OCR"):
        parser.add_section("OCR")
    parser.set("OCR", "ocr", engine)
    parser.set("OCR", "device", "cpu")
    parser.set("OCR", "実行ファイル", "")
    parser.set("OCR", "言語", "jpn")
    parser.set("OCR", "解像度", "300")
    parser.set("OCR", "中間データ出力", "1")
    with destination.open("w", encoding="utf-8") as stream:
        parser.write(stream)
    return destination


@pytest.fixture(scope="session")
def ocr_ini_factory(test_ini: Path, tmp_path_factory: pytest.TempPathFactory):
    directory = tmp_path_factory.mktemp("ocr-ini")
    def factory(engine: str) -> Path:
        return make_ocr_ini(test_ini, directory / f"kanpo_search_edu_{engine}.ini", engine)
    return factory


def _tesseract_jpn_available() -> bool:
    try:
        executable = kanpo_search.find_tesseract("")
        result = subprocess.run(
            [executable, "--list-langs"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        return result.returncode == 0 and "jpn" in result.stdout.split()
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return False


def pytest_configure(config):
    config.addinivalue_line("markers", "integration: 実PDFとOCRエンジンを使用する時間のかかる統合テスト")
    config.addinivalue_line("markers", "network: 官報PDFをインターネットから取得するテスト")


@pytest.fixture(scope="session")
def tesseract_available() -> bool:
    return _tesseract_jpn_available()


@pytest.fixture(scope="session")
def ndlocr_available() -> bool:
    return shutil.which("ndlocr-lite") is not None
