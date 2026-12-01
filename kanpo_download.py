import csv
import os
import time
from datetime import date
import configparser
from pathlib import Path
from urllib.parse import quote

try:
    import requests
except ImportError as e:
    msg = (
        "The 'requests' module is required but not installed.\n"
        "You can install it with: python -m pip install requests\n"
        f"Details: {e}"
    )
    print(msg)
    raise SystemExit(1)

# ==========================================
# 設定
# ==========================================

OWNER = "kanpo-downloader"

YEARS = list(range(2025, date.today().year + 1))

# スクリプトと同じ場所にあるINIファイル
INI_PATH = Path(__file__).with_suffix(".ini")

# 取得対象の種類
ALLOWED_TYPES = ("c", "g", "h", "m", "t")

# スクリプトと同じ場所に保存フォルダを作る
BASE_DIR = Path(__file__).resolve().parent / "官報PDF全件"

# サーバーへの負荷を抑える間隔
DELAY = 3.0

API = "https://api.github.com"

session = requests.Session()
session.headers.update({
    "User-Agent": "Kanpo-PDF-Downloader/1.0",
    "Accept": "application/vnd.github+json"
})

BASE_DIR.mkdir(exist_ok=True)

log_path = BASE_DIR / "download_log.csv"
# ==========================================
# メイン処理
# ==========================================

def main():

    target_types = load_target_types()

    if target_types is None:
        return

    all_files = []

    for year in YEARS:

        try:
            all_files.extend(get_pdf_list(year, target_types))

        except Exception as e:
            print(f"{year}年の一覧取得失敗: {e}")
            raise

    total = len(all_files)

    print("\n" + "=" * 45)
    print(f"ダウンロード対象：{total}件")
    print(f"保存先：{BASE_DIR}")
    print("=" * 45)

    if total == 0:
        print("PDFが見つかりませんでした。")
        return

    new_count = 0
    skip_count = 0
    error_count = 0

    new_log = not log_path.exists()

    with open(
        log_path,
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as logfile:

        writer = csv.writer(logfile)

        if new_log:
            writer.writerow([
                "年度",
                "ファイル名",
                "結果",
                "詳細"
            ])

        for i, item in enumerate(all_files, 1):

            status, detail = download_pdf(item)

            if status == "OK":
                new_count += 1

            elif status == "SKIP":
                skip_count += 1

            else:
                error_count += 1

            writer.writerow([
                item["year"],
                item["path"],
                status,
                detail
            ])

            logfile.flush()

            print(
                f"[{i}/{total}] {status} "
                f"{Path(item['path']).name}"
            )

            #SKIPはローカル処理のみなので待機しない
            if status != "SKIP":
                time.sleep(DELAY)

    print("\n" + "=" * 45)
    print("処理終了")
    print(f"新規ダウンロード：{new_count}")
    print(f"スキップ：{skip_count}")
    print(f"エラー：{error_count}")
    print(f"保存場所：{BASE_DIR}")
    print("=" * 45)


# ==========================================
# INIファイル読み込み
# ==========================================

def load_target_types():

    config = configparser.ConfigParser()

    # INIファイルがなければ作成して終了
    if not INI_PATH.exists():

        with open(INI_PATH, "w", encoding="utf-8-sig") as f:
            f.write(
                "[設定]\n"
                "# 官報PDFの取得対象を指定します。\n"
                "# h：本紙\n"
                "# g：号外\n"
                "# c：政府調達\n"
                "# m：目録\n"
                "# t：特別号外\n"
                "# 複数指定する場合はカンマで区切ってください。\n"
                "取得対象 = h, g\n"
            )

        print(f"INIファイルを作成しました：{INI_PATH}")
        print("取得対象をINIファイルで指定してから、再実行してください。")

        return None

    config.read(INI_PATH, encoding="utf-8-sig")

    # 取得対象を読み込み
    raw_types = config.get(
        "設定",
        "取得対象",
        fallback=", ".join(ALLOWED_TYPES)
    )

    target_types = tuple(
        dict.fromkeys(
            item.strip().lower()
            for item in raw_types.split(",")
            if item.strip()
        )
    )

    # 不正な設定値をチェック
    invalid_types = [
        item for item in target_types
        if item not in ALLOWED_TYPES
    ]

    if invalid_types:
        raise ValueError(
            f"INIファイルの取得対象が不正です：{invalid_types}"
        )

    if not target_types:
        raise ValueError("INIファイルの取得対象が設定されていません。")

    print(f"取得対象：{', '.join(target_types)}")

    return target_types


# ==========================================
# HTTP通信（リトライ付き）
# ==========================================

def get_request(url, stream=False):

    for attempt in range(4):

        try:
            response = session.get(
                url,
                timeout=(30, 180),
                stream=stream
            )

            if response.status_code in (403, 429):
                if response.headers.get("X-RateLimit-Remaining") == "0":
                    reset = int(
                        response.headers.get("X-RateLimit-Reset", 0)
                    )
                    wait = max(reset - int(time.time()) + 5, 60)
                    print(f"API制限です。{wait}秒待ちます。")
                    response.close()
                    time.sleep(wait)
                    continue

            response.raise_for_status()
            return response

        except requests.RequestException as e:

            print(f"通信エラー ({attempt + 1}/4): {e}")

            if attempt == 3:
                raise

            time.sleep(5 * (attempt + 1))

    raise RuntimeError("通信に失敗しました")


# ==========================================
# GitHubからPDF一覧取得
# ==========================================

def get_pdf_list(year, target_types):

    repo = f"kanpo-{year}"

    url = (
        f"{API}/repos/{OWNER}/{repo}"
        f"/git/trees/main?recursive=1"
    )

    print(f"\n{year}年の一覧を取得します")

    try:
        response = get_request(url)
        data = response.json()

    except requests.HTTPError as e:

        if e.response is not None and e.response.status_code == 404:
            print(f"{year}年のリポジトリはありません")
            return []

        raise

    if data.get("truncated"):
        raise RuntimeError(
            f"{year}年のファイル一覧が途中で切れています。"
            "完全取得できないため停止します。"
        )

    files = []

    for item in data.get("tree", []):

        path = item.get("path", "")
        filename = Path(path).name.lower()

        if (
            item.get("type") == "blob"
            and filename.endswith(".pdf")
            and len(filename) >= 13
            and filename[:8].isdigit()
            and filename[8] in target_types
        ):
            files.append({
                "year": year,
                "path": path,
                "size": item.get("size", 0)
            })

    print(f"PDF件数：{len(files)}")

    return files


# ==========================================
# PDFダウンロード
# ==========================================

def download_pdf(item):

    year = item["year"]
    path = item["path"]

    repo = f"kanpo-{year}"

    save_path = BASE_DIR / Path(path).name

    save_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    expected_size = item["size"]

    # ダウンロード済みならスキップ
    if (
        save_path.exists()
        and save_path.stat().st_size > 0
        and (
            expected_size == 0
            or save_path.stat().st_size == expected_size
        )
    ):
        return "SKIP", "保存済み"

    # 標準的なGitHub rawファイルURL
    encoded_path = quote(path, safe="/")

    url = (
        f"https://raw.githubusercontent.com/"
        f"{OWNER}/{repo}/main/{encoded_path}"
    )

    temp_path = save_path.with_name(
        save_path.name + ".part"
    )

    try:

        response = get_request(url, stream=True)

        try:
            with open(temp_path, "wb") as f:

                first_chunk = True

                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):

                    if not chunk:
                        continue

                    if first_chunk:
                        if not chunk.startswith(b"%PDF-"):
                            raise ValueError("PDF形式ではありません")
                        first_chunk = False

                    f.write(chunk)

                if first_chunk:
                    raise ValueError("空のファイルです")

        finally:
            response.close()

        actual_size = temp_path.stat().st_size

        if expected_size and actual_size != expected_size:
            raise ValueError(
                f"サイズ不一致: {actual_size}/{expected_size}"
            )

        os.replace(temp_path, save_path)

        return "OK", str(actual_size)

    except Exception as e:

        if temp_path.exists():
            temp_path.unlink()

        return "ERROR", str(e)


if __name__ == "__main__":
    main()
