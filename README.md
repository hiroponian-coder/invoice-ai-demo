# invoice-ai-demo: 請求書PDFの読み取りと転記（AIデモ）

フォルダに入れた請求書のPDFを AI（Claude）に読ませて、項目を CSV（Excel で開けます）に1行ずつ転記する、小さな見本です。
AI の答えをそのまま信じず、**足し算が合うか・日付が正しいか・必須項目が欠けていないか**を機械で確かめ、怪しいものには「要確認」と理由を付けて人に回します。

> **これは「架空の請求書」を使ったデモです。** `sample_invoices/` の4枚は、会社名・住所・電話・口座をすべて架空にして作ったもので、実在の会社や取引とは関係ありません。

**English summary**

A small demo that reads invoice PDFs with an LLM (Claude), writes one CSV row per invoice, and runs rule checks on the result (subtotal + tax = total, dates, missing fields, values that must appear in the PDF text). Rows that fail a check are marked "needs review" with a reason.

![Example output](docs/invoice_output.png)

- Example run: 4 fictional text-based PDFs, 1 of them marked for review. This shows how it behaves; it is not an accuracy figure.
- Run with: Claude Code CLI (`--backend cli`). The Anthropic API path is in the code but has not been run.
- Not checked: scanned (image-only) PDFs, real invoice layouts, other models. Rule checks flag selected issues only; a person must still review the output.

## 何をするか

取り出す項目: 請求元、請求書番号、発行日、支払期限、小計、消費税（8%・10%別）、合計、振込先、明細の行数

## 流れ

```
PDF のフォルダ
   │  ① 文字を取り出す（PyMuPDF）。画像だけで文字が取れないPDFは人に回す
   ▼
Claude に項目を JSON で答えさせる
   │  ② 形（JSON Schema）を指定。書かれていない項目は推測させず null
   ▼
検証（AI の答えを信じない）
   │  ③ 小計＋税＝合計 / 明細の合計＝小計 / 日付の形式と前後
   │     必須項目の欠け / 金額・番号がPDFの文字に実在するか
   ▼
CSV に1行追記 ──→ 合わないものは「要確認」列に理由
   │
   ▼
処理済みの記録（processed.json）… 同じPDFは2回処理しない
```

## 使い方

必要なもの: Python 3.10 以上、`pip install -r requirements.txt`、そして次のどちらか。

- Claude Code（`claude` コマンド、ログイン済み）… API キーなしで動く、既定の方式
- 環境変数 `ANTHROPIC_API_KEY` … あれば Anthropic API（構造化出力）を使う

```bash
python invoice_reader.py                       # sample_invoices/ を処理 → output/invoices.csv
python invoice_reader.py 請求書フォルダ -o 出力フォルダ
python invoice_reader.py --backend cli         # 方式を強制（auto / cli / api）
python invoice_reader.py --force               # 処理済みも、もう一度処理
```

- 使うモデルは `CLAUDE_MODEL` 環境変数で変えられます（既定は `claude-sonnet-5-5`）。
- サンプルPDFを作り直すときは `python make_sample_pdfs.py`（Windows のフォントを使います）。

## 実行結果（`sample_output/`）

`sample_output/invoices.csv` は、CLI 方式で4枚を実際に処理した結果そのものです（手では編集していません）。

| PDF | 特徴 | 結果 |
|---|---|---|
| 01 標準 | 税10%のみ、一般的な書式 | OK |
| 02 書式違い | 和暦、税込表示、縦に並べたレイアウト | OK（和暦を西暦に直せた） |
| 03 税率混在 | 8%（軽減税率の※）と10%が混在 | OK（税を8%・10%別に分けられた） |
| 04 崩れ表と備考 | 表の列がずれる、値引きが備考欄だけにある、支払期限が日付で書かれていない | **要確認**（支払期限が読み取れない／小計＋税が合計と合わない） |

04 は、備考欄の値引き（5,000円）で請求額が合わなくなっている請求書です。AI は印字された数字を正しく読めていますが、検証が「計算が合わない」ことを見つけて人に回します。AI が読めたかどうかではなく、**合わないものを人に見せる仕組み**が壊れにくさの要です。

## 検証の考え方

- AI は間違えることがある前提で、答えの後ろに必ず検証を置く。
- 検証は、AI を使わない単純な計算と照合にする（AI に AI を確かめさせない）。
- 合わないときは捨てずに、CSV に行を残して「要確認」と理由を書く。人は要確認の行だけ見ればよい。
- 失敗（AI の呼び出しエラーなど）は処理済みに記録しない。次の実行で自動的にやり直される。
- 検証の中身は `invoice_reader.py` の `validate()` にまとまっているので、会社のルール（例: 支払期限は発行日から60日以内）を足しやすくしてあります。

## 実際の業務に入れるときの拡張

- **メール添付の自動取得**: 請求書メールの添付PDFを、Gmail や Outlook から決まったフォルダに保存してから、このスクリプトに渡す。
- **スプレッドシートへの転記**: CSV の代わりに Google スプレッドシートや Excel の表に追記する。「要確認」の行に色を付ける。
- **GAS 版**: Google Drive のフォルダ監視（時間トリガー）→ PDF の文字取得 → Claude API 呼び出し → スプレッドシートに追記、までを Google Apps Script だけで組むこともできる（同じ流れ・同じ検証）。
- **会社ごとの項目**: 勘定科目の仮分類、取引先マスタとの照合、重複請求書番号の検出、承認フローへの連携。
- **個人情報・機密**: 実際の請求書を外部の AI に送ってよいか、保存先をどこにするかは、導入先と最初に決める。

## ファイル

| ファイル | 内容 |
|---|---|
| `invoice_reader.py` | 本体（読み取り・検証・CSV・処理済み記録） |
| `make_sample_pdfs.py` | 架空の請求書PDFを作るスクリプト |
| `sample_invoices/` | 架空の請求書PDF 4枚 |
| `sample_output/` | 実行結果（`invoices.csv`、`processed.json`） |

## 制限

- 文字が埋め込まれたPDFが対象です。スキャン画像のPDFは「要確認」ではなく失敗として人に回します（OCR や画像読み取りは別途）。
- API 方式（`ANTHROPIC_API_KEY`）は、このデモの作成時点では実行して確かめていません。確かめたのは CLI 方式です。
- 試作です。実業務に使うには、実際の請求書の書式での確認と、検証ルールの調整が必要です。
