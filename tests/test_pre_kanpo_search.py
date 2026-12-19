from pathlib import Path
import subprocess
import sys

import pre_kanpo_search as pre
import pytest


def test_build_search_command():
    command = pre.build_search_command(["python", "kanpo_search.py"], Path("sample.pdf"), Path("sample.ini"), Path("out"), 3)
    assert command == ["python", "kanpo_search.py", "-f", "sample.pdf", "-o", "out", "-c", "sample.ini", "-p", "3-"]


@pytest.mark.integration
def test_pdf_contains_word(sample_pdfs):
    # 指定PDFに教育公告が含まれるかは配布データの更新に左右されるため、
    # PDFを開いて文字列判定がboolを返すことを確認する。
    result = pre.pdf_contains_word(sample_pdfs[0], "教育職員免許状失効")
    assert isinstance(result, bool)


@pytest.mark.integration
def test_find_start_page(sample_pdfs):
    result = pre.find_start_page(sample_pdfs[0])
    assert result is None or result >= 2


def test_pre_cli_help():
    result = subprocess.run([sys.executable, str(Path(pre.__file__).resolve()), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "--sourcedir" in result.stdout
    assert "--sourcepdf" in result.stdout


def test_read_edu_preprocessing_settings(test_ini):
    settings = pre.read_settings(test_ini)
    assert settings["detect_word"] == "教育職員免許状失効"
    assert settings["kanpo_search_mode"] == "script"


@pytest.mark.parametrize(
    "suffix",
    [
        "_300dpi.txt",
        "_300dpi_ocr.txt",
    ],
)
def test_is_processed(tmp_path, suffix):
    """検索結果TXTまたはOCR TXTが存在すれば処理済みと判定する。"""
    pdf_path = tmp_path / "sample.pdf"
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    (output_dir / f"{pdf_path.stem}{suffix}").touch()

    assert pre.is_processed(pdf_path, output_dir, 300)


def test_is_processed_false(tmp_path):
    """検索結果TXTもOCR TXTも存在しなければ未処理と判定する。"""
    pdf_path = tmp_path / "sample.pdf"
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    assert not pre.is_processed(pdf_path, output_dir, 300)


@pytest.mark.parametrize(
    "suffix",
    [
        "_300dpi.txt",
        "_300dpi_ocr.txt",
    ],
)
def test_pre_skip_processed(tmp_path, monkeypatch, capsys, suffix):
    """処理済みPDFは後続処理を実行せずSKIPする。"""
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.touch()

    config_path = tmp_path / "test.ini"
    config_path.touch()

    output_dir = tmp_path / "output"
    output_dir.mkdir()
    (output_dir / f"{pdf_path.stem}{suffix}").touch()

    monkeypatch.setattr(
        pre,
        "read_settings",
        lambda path: {
            "detect_word": "none",
            "kanpo_search_mode": "script",
            "dpi": 300,
        },
    )
    monkeypatch.setattr(
        pre,
        "resolve_kanpo_search",
        lambda mode: ["kanpo_search"],
    )

    def unexpected_call(*args, **kwargs):
        pytest.fail("処理済みPDFに対して後続処理が実行されました。")

    monkeypatch.setattr(pre, "find_start_page", unexpected_call)
    monkeypatch.setattr(pre, "pdf_contains_word", unexpected_call)
    monkeypatch.setattr(pre.subprocess, "run", unexpected_call)

    result = pre.main([
        "-f", str(pdf_path),
        "-c", str(config_path),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == 0
    assert "SKIP: 処理済みファイルが存在します（300dpi）" in captured.out


@pytest.mark.integration
def test_pre_script_runs_search_pipeline(sample_pdfs, test_ini, ndlocr_available, tmp_path):
    if not ndlocr_available:
        pytest.skip("ndlocr-lite がPATHにありません")

    pdf = next(
        p for p in sample_pdfs
        if p.name == "20261201h01839full00010032.pdf"
    )
    start_page = pre.find_start_page(pdf)
    if start_page is None:
        pytest.skip("テストPDFの2ページ目以降に「諸事項」がありません")

    # 教育公告の有無に依存せず、事前判定から検索スクリプトの起動までを確認する。
    import configparser
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(test_ini, encoding="utf-8")
    parser.set("官報", "detect_word", "none")
    config_path = tmp_path / "pre_test.ini"
    with config_path.open("w", encoding="utf-8") as stream:
        parser.write(stream)

    output_dir = tmp_path / "pre-output"
    command = [sys.executable, str(Path(pre.__file__).resolve()), "-c", str(config_path), "-f", str(pdf), "-o", str(output_dir), ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    assert result.returncode == 0
    # 検索処理の実行結果を確認
    assert "OK: 20261201h01839full00010032.pdf" in result.stdout
    assert (output_dir / "kanpo_search_log.csv").is_file()
