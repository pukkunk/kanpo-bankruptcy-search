# 官報PDF事前処理スクリプト

`pre_kanpo_search.py` は、官報PDFを本検索の前に確認し、検索対象となるページを特定してから `kanpo_search.py` を実行するための事前処理スクリプトです。

PDF内の指定キーワードや「諸事項」の掲載ページを検出し、不要なPDFやページのOCR処理を省略することで、処理時間を短縮します。

## 主な機能

- PDF内の指定キーワードを検索し、存在しないPDFをSKIP
- INIファイルで検出キーワードを指定
- `detect_word=none` でキーワード検出を省略
- 2ページ目以降から「諸事項」の掲載ページを検出
- 検出したページを検索開始ページとして指定
- `kanpo_search.py` の実行と連携
- `kanpo_search.py` または実行ファイル（exe等）の起動方法をINIファイルで切り替え
- PDFファイルを1つ、またはフォルダー単位で指定可能
- PDFファイルを日付の新しい順、または古い順に並べ替えて処理

## 実行方法

### 基本的な実行

```cmd
uv run pre_kanpo_search.py
```

INIファイルを指定する場合：

```cmd
uv run pre_kanpo_search.py -i kanpo_search.ini
```

`-i` を省略した場合は、同じフォルダーにある `kanpo_search.ini` を使用します。

### PDFフォルダーを指定

```cmd
uv run pre_kanpo_search.py --sourcedir "官報PDF"
```

### PDFファイルを指定

```cmd
uv run pre_kanpo_search.py -f "官報PDF.pdf"
```

複数のPDFファイルを指定することもできます。

```cmd
uv run pre_kanpo_search.py -f "20261204h01842full00010032.pdf" "20261203h01841full00010032.pdf"
```

`--sourcedir` と `-f` は排他的です。同時に指定することはできません。

### 処理順の指定

PDFファイル名の先頭8桁の日付（`YYYYMMDD`）を基準に、処理順を指定できます。

| 指定 | 処理順 |
|---|---|
| 省略時 | 新しい日付順（既定値） |
| `--order new` | 新しい日付順 |
| `--order old` | 古い日付順 |

新しい日付順で処理する場合：

```cmd
uv run pre_kanpo_search.py -s "官報PDF" --order new
```

古い日付順で処理する場合：

```cmd
uv run pre_kanpo_search.py -s "官報PDF" --order old
```

`--order` を省略した場合は、新しい日付順で処理します。

同じ日付のPDFが複数ある場合は、ファイル名の残りの部分も含めて降順または昇順で並べ替えます。

## コマンドラインオプション

| オプション | 説明 |
|---|---|
| `-i` / `--ini` | 使用するINIファイルを指定します。省略時は `kanpo_search.ini` を使用します。 |
| `-s` / `--sourcedir` | 入力PDFが格納されているフォルダーを指定します。 |
| `-f` / `--sourcepdf` | 入力PDFファイルを指定します。複数指定可能です。 |
| `-o` / `--output` | 検索結果の出力フォルダーを指定します。省略時は `検索結果` を使用します。 |
| `--order` | PDFの処理順を指定します。`new`（新しい順）または `old`（古い順）。省略時は `new` です。 |
| `-v` / `--version` | スクリプトのバージョンを表示します。 |
| `-h` / `--help` | ヘルプを表示します。 |

## INIファイルの設定

`kanpo_search.ini` の設定を使用します。

### [官報] セクション

| 設定項目 | 説明 |
|---|---|
| `detect_word` | PDF全体から検出するキーワードを指定します。指定した文字列が見つからないPDFはSKIPします。 |

`detect_word` の設定例：

```ini
[官報]
detect_word=教育職員免許状失効
```

指定したキーワードがPDF内に存在しない場合は、対象PDFをSKIPします。

設定例：

```text
SKIP: 指定した検索語が見つかりません（教育職員免許状失効）
```

キーワード検出を行わない場合は、`none` を指定します。

```ini
[官報]
detect_word=none
```

この場合、指定キーワードの検出処理を省略します。

### [事前処理] セクション

`kanpo_search.py` の起動方法を指定します。

```ini
[事前処理]
kanpo_search_mode=script
```

| 設定値 | 動作 |
|---|---|
| `script` | `kanpo_search.py` をPythonから実行します。 |
| `exe` | PATHに登録された `kanpo_search` を実行します。 |

`script` の場合は、実行中のPython環境を使用して同じフォルダーにある `kanpo_search.py` を起動します。

`exe` の場合は、PATH上に登録された実行ファイルを起動します。WindowsとLinuxの実行ファイル名の拡張子の違いは意識する必要がありません。

## 処理の流れ

1. 入力PDFを取得します。
2. PDFファイル名の日付を基準に、指定された処理順で並べ替えます。
3. INIファイルの `detect_word` に指定されたキーワードをPDF全体から検索します。
4. 指定キーワードが見つからない場合は、対象PDFをSKIPします。
5. 2ページ目以降から「諸事項」の掲載ページを検出します。
6. 「諸事項」が見つからない場合は、対象PDFをSKIPします。
7. 検出したページを検索開始ページとして `kanpo_search.py` に渡します。
8. `kanpo_search.py` が指定ページ以降を対象に、通常のOCR・公告検索を実行します。

`detect_word=none` の場合は、手順3のキーワード検出を省略します。

## kanpo_search.py との連携

検出した開始ページは、`kanpo_search.py` の `-p` オプションに渡します。

例えば、7ページ目で「諸事項」が検出された場合は、次のように実行します。

```cmd
kanpo_search.py -p 7-
```

これにより、7ページ目から最後のページまでを検索対象にします。

## 注意事項

- PDF内の文字情報を利用してキーワードや「諸事項」を検出します。
- 画像だけで構成されたPDFなど、文字情報を取得できない場合は正しく検出できないことがあります。
- 「諸事項」は2ページ目以降を検索対象とします。
- 処理順はPDFファイル名の先頭8桁の日付を基準にします。
- 本スクリプトは事前判定を担当し、OCR処理や公告検索は `kanpo_search.py` に任せます。
- `kanpo_search_mode=exe` を使用する場合は、`kanpo_search` がPATHから実行できる状態にしてください。
