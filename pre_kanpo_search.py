# -*- coding: utf-8 -*-
"""官報PDFの事前判定を行い、kanpo_search.pyを起動する。"""

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import pypdfium2 as pdfium
except ImportError as e:
    print(
        "pypdfium2 がインストールされていません。\n"
        "uv add pypdfium2 でインストールしてください。\n"
        f"詳細: {e}"
    )
    raise SystemExit(1)

try:
    import ini_cfg_parser as ini
except ImportError as e:
    msg = "The 'ini_cfg_parser' module is required but not installed.\n"
    msg += "You can install it with: python -m pip install ini_cfg_parser\n"
    msg += f"Details: {e}"
    print(msg)
    raise SystemExit(1)

__version__ = "0.0.5"


def main(args=None) -> int:
    """コマンドライン引数を解析し、対象PDFごとに事前判定・検索を行う。"""
    parser = argparse.ArgumentParser(
        description="官報PDFを事前判定し、該当ページ以降をkanpo_search.pyで検索します。"
    )
    parser.add_argument(
        "-c", "--config", 
        default="kanpo_search.ini",
        help="設定INIファイル（既定値: kanpo_search.ini）",
    )
    parser.add_argument(
        "--sort",
        choices=["new", "old"],
        default="new",
        help="PDFの処理順（new: 新しい順、old: 古い順、既定値: new）",
    )

    # 入力PDF指定と入力フォルダー指定は排他的にする。
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "-f", "--sourcepdf",
        nargs="+",
        help="入力PDFファイル（複数指定可）",
    )
    source_group.add_argument(
        "-s", "--sourcedir",
        help="入力PDFが格納されたフォルダー（直下のPDFが対象）",
    )
    parser.add_argument(
        "-o", "--output",
        default=DEFAULT_OUTPUT_DIR,
        help=f"検索結果の出力フォルダー（既定値: {DEFAULT_OUTPUT_DIR}）",
    )
    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"%(prog)s version={__version__}",
    )

    parsed = parser.parse_args(args)
    ini_path = Path(parsed.config).expanduser().resolve()
    output_dir = Path(parsed.output).expanduser().resolve()

    if not ini_path.is_file():
        print(f"INIファイルが見つかりません: {ini_path}")
        return 1

    try:
        settings = read_settings(ini_path)
        detect_word = settings["detect_word"]
        search_mode = settings["kanpo_search_mode"]
        dpi = settings["dpi"]

        if search_mode not in ("script", "exe"):
            raise ValueError(
                "[事前処理] kanpo_search_mode は script または exe を指定してください。"
            )

        if parsed.sourcepdf:
            pdf_files = [
                Path(item).expanduser().resolve()
                for item in parsed.sourcepdf
            ]
        else:
            source_dir = Path(parsed.sourcedir).expanduser().resolve()
            if not source_dir.is_dir():
                print(f"入力フォルダーが見つかりません: {source_dir}")
                return 1
            pdf_files = sorted(
                (
                    item.resolve()
                    for item in source_dir.iterdir()
                    if item.is_file() and item.suffix.lower() == ".pdf"
                ),
                key=lambda item: item.name.lower(),
                reverse=(parsed.sort == "new"),  #処理順を指定
            )

        if not pdf_files:
            print("処理対象のPDFがありません。")
            return 1

        output_dir.mkdir(parents=True, exist_ok=True)
        search_command = resolve_kanpo_search(search_mode)

    except (OSError, ValueError, FileNotFoundError) as e:
        print(f"設定または起動ファイルの確認に失敗しました: {e}")
        return 1

    print(f"INI          : {ini_path}")
    print(f"検索語       : {detect_word}")
    print(f"起動モード   : {search_mode}")
    print(f"検索結果出力 : {output_dir}")
    print(f"対象PDF      : {len(pdf_files)} 件")
    print("=" * 72)

    overall_result = 0
    total_start = time.perf_counter()

    for index, pdf_path in enumerate(pdf_files, start=1):
        print(f"\n[{index}/{len(pdf_files)}] {pdf_path.name}")

        if not pdf_path.is_file():
            print(f"SKIP: PDFファイルが見つかりません: {pdf_path}")
            continue

        if is_processed(pdf_path, output_dir, dpi):
            print(f"SKIP: 処理済みファイルが存在します（{dpi}dpi）")
            continue

        try:
            if detect_word.lower() != "none":
                if not pdf_contains_word(pdf_path, detect_word):
                    print(
                        f"SKIP: 指定した検索語が見つかりません "
                        f"（{detect_word}）"
                    )
                    continue

            start_page = find_start_page(pdf_path)
            if start_page is None:
                print("SKIP: 2ページ目以降に「諸事項」が見つかりません。")
                continue

            print(f"「諸事項」検出ページ: {start_page}")
            command = build_search_command(
                search_command,
                pdf_path,
                ini_path,
                output_dir,
                start_page,
            )
            print("kanpo_search を起動します。")

            result = subprocess.run(command, check=False)
            if result.returncode == 0:
                print(f"OK: {pdf_path.name}")
            else:
                print(
                    f"ERROR: kanpo_search の終了コード "
                    f"{result.returncode}: {pdf_path.name}"
                )
                overall_result = 1

        except Exception as e:
            print(f"ERROR: {pdf_path.name}: {type(e).__name__}: {e}")
            overall_result = 1

    elapsed = time.perf_counter() - total_start
    print("\n" + "=" * 72)
    print(f"事前処理完了: {len(pdf_files)} 件")
    print(f"処理時間    : {elapsed:.2f} 秒")
    return overall_result


def read_settings(ini_path: Path) -> dict:
    """INIから事前処理に必要な設定を読み込む。"""
    ini_parser = ini.IniParser(
        str(ini_path),
        get_ini_dict_val(),
        "utf8",
    )

    detect_word = ini_parser.get("官報", "detect_word").strip()
    search_mode = ini_parser.get("事前処理", "kanpo_search_mode").strip().lower()
    dpi = int(ini_parser.get("OCR", "解像度"))

    return {
        "detect_word": detect_word,
        "kanpo_search_mode": search_mode,
        "dpi": dpi,
    }

def is_processed(pdf_path: Path, output_dir: Path, dpi: int) -> bool:
    """検索結果またはOCR結果が存在する場合は処理済みと判定する。"""
    output_path = output_dir / f"{pdf_path.stem}_{dpi}dpi.txt"
    ocr_output_path = output_dir / f"{pdf_path.stem}_{dpi}dpi_ocr.txt"

    return output_path.is_file() or ocr_output_path.is_file()

def pdf_contains_word(pdf_path: Path, keyword: str) -> bool:
    """PDF全ページのテキストを調べ、指定語が存在するか判定する。"""
    normalized_keyword = normalize_text(keyword)

    with pdfium.PdfDocument(str(pdf_path)) as document:
        for page_index in range(len(document)):
            page = document[page_index]
            try:
                textpage = page.get_textpage()
                try:
                    page_text = textpage.get_text_range()
                finally:
                    textpage.close()
            finally:
                page.close()

            if normalized_keyword in normalize_text(page_text):
                return True

    return False


def find_start_page(pdf_path: Path) -> int | None:
    """1ページ目に「諸事項」が2回以上あれば1ページ目、それ以外は2ページ目以降を検索する。"""
    keyword = normalize_text(START_KEYWORD)

    with pdfium.PdfDocument(str(pdf_path)) as document:
        # 1ページ目に「諸事項」が2回以上あれば、1ページ目から処理する。
        if len(document) > 0:
            page = document[0]
            try:
                textpage = page.get_textpage()
                try:
                    first_text = textpage.get_text_range()
                finally:
                    textpage.close()
            finally:
                page.close()

            if normalize_text(first_text).count(keyword) >= 2:
                return 1

        # 1ページ目の出現回数が1回以下なら、従来どおり2ページ目以降を検索する。
        for page_index in range(1, len(document)):
            page = document[page_index]
            try:
                textpage = page.get_textpage()
                try:
                    page_text = textpage.get_text_range()
                finally:
                    textpage.close()
            finally:
                page.close()

            if keyword in normalize_text(page_text):
                return page_index + 1

    return None


def normalize_text(value: str) -> str:
    """空白・改行の違いを除いて文字列を比較する。"""
    return "".join(str(value).split())


def resolve_kanpo_search(mode: str) -> list[str]:
    """script/exe設定に応じてkanpo_searchの起動コマンドを解決する。"""
    script_dir = Path(__file__).resolve().parent

    if mode == "script":
        script_path = script_dir / KANPO_SEARCH_SCRIPT
        if not script_path.is_file():
            raise FileNotFoundError(
                f"kanpo_search.py が見つかりません: {script_path}"
            )
        return [sys.executable, str(script_path)]

    executable = shutil.which(KANPO_SEARCH_COMMAND)
    if not executable:
        raise FileNotFoundError(
            "PATHから kanpo_search が見つかりません。"
            "kanpo_search.exe（Windows）または kanpo_search（Linux）を"
            "PATHに設定してください。"
        )
    return [executable]


def build_search_command(
    base_command: list[str],
    pdf_path: Path,
    ini_path: Path,
    output_dir: Path,
    start_page: int,
) -> list[str]:
    """kanpo_search.pyに渡すコマンドライン引数を組み立てる。"""
    return [
        *base_command,
        "-f", str(pdf_path),
        "-o", str(output_dir),
        "-c", str(ini_path),
        "-p", f"{start_page}-",
    ]


def get_ini_dict_val() -> ini.IniDict:
    """INI設定の初期値を定義する。"""
    return {
        "官報": {
            "detect_word": {"type": str, "inf": "none"},  # 検索語
        },
        "事前処理": {
            "kanpo_search_mode": {"type": str, "inf": "script"},  # 起動モード
        },
        "OCR": {
            "解像度": {"type": int, "inf": 300},
        },
    }

# 設定値・固定値
DEFAULT_OUTPUT_DIR = "検索結果"
START_KEYWORD = "諸事項"
KANPO_SEARCH_SCRIPT = "kanpo_search.py"
KANPO_SEARCH_COMMAND = "kanpo_search"


if __name__ == "__main__":
    sys.exit(main())
