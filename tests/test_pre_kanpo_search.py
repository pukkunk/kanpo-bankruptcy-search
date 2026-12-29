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


@pytest.mark.parametrize(
    ("page_texts", "expected"),
    [
        (["諸事項 諸事項"], 1),                  #1ページ目に2回
        (["諸事項", "諸事項"], 2),                #1ページ目に1回、2ページ目にあり
        (["諸事項", "本文", "諸事項"], 3),         #3ページ目にあり
        (["諸事項", "本文"], None),                #1ページ目に1回、以降になし
        (["本文", "本文"], None),                  #どこにもなし
        (["諸事項諸事項諸事項"], 1),               #3回でも1ページ目
    ],
)
def test_find_start_page_conditions(monkeypatch, tmp_path, page_texts, expected):
    """1ページ目の出現回数に応じた検索開始ページを確認する。"""

    class FakeTextPage:
        def __init__(self, text):
            self.text = text

        def get_text_range(self):
            return self.text

        def close(self):
            pass

    class FakePage:
        def __init__(self, text):
            self.text = text

        def get_textpage(self):
            return FakeTextPage(self.text)

        def close(self):
            pass

    class FakeDocument:
        def __init__(self, path):
            self.pages = [FakePage(text) for text in page_texts]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __len__(self):
            return len(self.pages)

        def __getitem__(self, index):
            return self.pages[index]

    monkeypatch.setattr(
        pre.pdfium,
        "PdfDocument",
        FakeDocument,
    )

    result = pre.find_start_page(tmp_path / "sample.pdf")

    assert result == expected


@pytest.mark.integration
def test_find_start_page_first_page(sample_pdfs):
    """1ページ目に「諸事項」が2回以上あるPDFを1ページ目から処理する。"""

    #sample_pdfsから対象PDFを取得
    pdf = next(
        (
            p for p in sample_pdfs
            if p.name == "20261225g00281full00010064.pdf"
        ),
        None,
    )

    if pdf is None:
        pytest.skip("テスト用PDFがsample_pdfsにありません")

    # 1ページ目の「諸事項」の出現回数を確認
    with pre.pdfium.PdfDocument(str(pdf)) as document:
        assert len(document) > 0

        page = document[0]
        try:
            textpage = page.get_textpage()
            try:
                first_text = textpage.get_text_range()
            finally:
                textpage.close()
        finally:
            page.close()

    keyword = pre.normalize_text(pre.START_KEYWORD)
    count = pre.normalize_text(first_text).count(keyword)

    assert count >= 2, f"1ページ目の「諸事項」が2回未満です: {count}回"

    # 1ページ目から処理することを確認
    assert pre.find_start_page(pdf) == 1


@pytest.mark.integration
def test_find_start_page_other_pdfs(sample_pdfs):
    """専用PDF以外は1ページ目の出現回数が2回未満で、1ページ目から処理しない。"""

    target = "20261225g00281full00010064.pdf"

    for pdf in sample_pdfs:
        if pdf.name == target:
            continue

        with pre.pdfium.PdfDocument(str(pdf)) as document:
            assert len(document) > 0

            page = document[0]
            try:
                textpage = page.get_textpage()
                try:
                    first_text = textpage.get_text_range()
                finally:
                    textpage.close()
            finally:
                page.close()

        keyword = pre.normalize_text(pre.START_KEYWORD)
        count = pre.normalize_text(first_text).count(keyword)

        assert count < 2, (
            f"{pdf.name}: 1ページ目の「諸事項」が2回以上あります: {count}回"
        )

        assert pre.find_start_page(pdf) != 1, (
            f"{pdf.name}: 1ページ目から処理されています"
        )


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
        pytest.skip("テストPDFに検索対象の「諸事項」がありません")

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


#pdf_contains_word() の正常系テスト
@pytest.mark.parametrize(
    ("page_texts", "keyword", "expected"),
    [
        (["本文", "教育職員免許状失効"], "教育職員免許状失効", True),
        (["本文", "公告内容"], "教育職員免許状失効", False),
        (["教育 職員\n免許状失効"], "教育職員免許状失効", True),
    ],
)
def test_pdf_contains_word_conditions(
    monkeypatch, tmp_path, page_texts, keyword, expected
):
    """PDF内の指定文字列の有無を確認する。"""

    class FakeTextPage:
        def __init__(self, text):
            self.text = text

        def get_text_range(self):
            return self.text

        def close(self):
            pass

    class FakePage:
        def __init__(self, text):
            self.text = text

        def get_textpage(self):
            return FakeTextPage(self.text)

        def close(self):
            pass

    class FakeDocument:
        def __init__(self, path):
            self.pages = [FakePage(text) for text in page_texts]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __len__(self):
            return len(self.pages)

        def __getitem__(self, index):
            return self.pages[index]

    monkeypatch.setattr(pre.pdfium, "PdfDocument", FakeDocument)

    result = pre.pdf_contains_word(
        tmp_path / "sample.pdf",
        keyword,
    )

    assert result is expected


#resolve_kanpo_search() のscriptモード
def test_resolve_kanpo_search_script(monkeypatch, tmp_path):
    script = tmp_path / "pre_kanpo_search.py"
    script.touch()

    search_script = tmp_path / "kanpo_search.py"
    search_script.touch()

    monkeypatch.setattr(pre, "__file__", str(script))

    result = pre.resolve_kanpo_search("script")

    assert result == [
        sys.executable,
        str(search_script),
    ]


#resolve_kanpo_search() のscriptファイルなし
def test_resolve_kanpo_search_script_not_found(monkeypatch, tmp_path):
    script = tmp_path / "pre_kanpo_search.py"
    script.touch()

    monkeypatch.setattr(pre, "__file__", str(script))

    with pytest.raises(FileNotFoundError):
        pre.resolve_kanpo_search("script")


#resolve_kanpo_search() のexeモード
def test_resolve_kanpo_search_exe(monkeypatch):
    monkeypatch.setattr(
        pre.shutil,
        "which",
        lambda command: "C:/tools/kanpo_search.exe",
    )

    result = pre.resolve_kanpo_search("exe")

    assert result == ["C:/tools/kanpo_search.exe"]


#resolve_kanpo_search() のexeファイルなし
def test_resolve_kanpo_search_exe_not_found(monkeypatch):
    monkeypatch.setattr(pre.shutil, "which", lambda command: None)

    with pytest.raises(FileNotFoundError):
        pre.resolve_kanpo_search("exe")


#main() のテスト用共通設定
def _prepare_main_test(monkeypatch, tmp_path, detect_word="none"):
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.touch()

    config_path = tmp_path / "test.ini"
    config_path.touch()

    output_dir = tmp_path / "output"

    monkeypatch.setattr(
        pre,
        "read_settings",
        lambda path: {
            "detect_word": detect_word,
            "kanpo_search_mode": "script",
            "dpi": 300,
        },
    )

    monkeypatch.setattr(
        pre,
        "resolve_kanpo_search",
        lambda mode: ["python", "kanpo_search.py"],
    )

    monkeypatch.setattr(pre, "is_processed", lambda *args: False)

    return pdf_path, config_path, output_dir


#main() 検索語が見つからない場合
def test_main_detect_word_not_found(monkeypatch, tmp_path, capsys):
    pdf_path, config_path, output_dir = _prepare_main_test(
        monkeypatch,
        tmp_path,
        detect_word="教育職員免許状失効",
    )

    monkeypatch.setattr(pre, "pdf_contains_word", lambda *args: False)

    def unexpected_call(*args, **kwargs):
        pytest.fail("検索語がないPDFに対して後続処理が実行されました。")

    monkeypatch.setattr(pre, "find_start_page", unexpected_call)
    monkeypatch.setattr(pre.subprocess, "run", unexpected_call)

    result = pre.main([
        "-f", str(pdf_path),
        "-c", str(config_path),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == 0
    assert "SKIP: 指定した検索語が見つかりません" in captured.out


#main() 「諸事項」が見つからない場合
def test_main_start_page_not_found(monkeypatch, tmp_path, capsys):
    pdf_path, config_path, output_dir = _prepare_main_test(
        monkeypatch,
        tmp_path,
    )

    monkeypatch.setattr(pre, "find_start_page", lambda path: None)

    def unexpected_call(*args, **kwargs):
        pytest.fail("開始ページがないPDFに対して検索が実行されました。")

    monkeypatch.setattr(pre.subprocess, "run", unexpected_call)

    result = pre.main([
        "-f", str(pdf_path),
        "-c", str(config_path),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == 0
    assert "SKIP: 検索対象の「諸事項」が見つかりません。" in captured.out


#main() subprocess異常終了
def test_main_subprocess_error(monkeypatch, tmp_path, capsys):
    pdf_path, config_path, output_dir = _prepare_main_test(
        monkeypatch,
        tmp_path,
    )

    monkeypatch.setattr(pre, "find_start_page", lambda path: 3)

    class FakeResult:
        returncode = 2

    monkeypatch.setattr(
        pre.subprocess,
        "run",
        lambda *args, **kwargs: FakeResult(),
    )

    result = pre.main([
        "-f", str(pdf_path),
        "-c", str(config_path),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == 1
    assert "ERROR: kanpo_search の終了コード 2" in captured.out


#main() subprocess例外発生
def test_main_subprocess_exception(monkeypatch, tmp_path, capsys):
    pdf_path, config_path, output_dir = _prepare_main_test(
        monkeypatch,
        tmp_path,
    )

    monkeypatch.setattr(pre, "find_start_page", lambda path: 3)

    def raise_error(*args, **kwargs):
        raise OSError("テスト用エラー")

    monkeypatch.setattr(pre.subprocess, "run", raise_error)

    result = pre.main([
        "-f", str(pdf_path),
        "-c", str(config_path),
        "-o", str(output_dir),
    ])

    captured = capsys.readouterr()

    assert result == 1
    assert "ERROR: sample.pdf: OSError: テスト用エラー" in captured.out
