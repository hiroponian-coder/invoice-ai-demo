"""請求書 PDF を読み取って CSV に1行ずつ転記する（デモ）。

流れ:
  PDF → 文字を取り出す → Claude に項目を JSON で答えさせる
      → 検証（足し算・日付・必須項目・PDF原文との照合）→ CSV に1行追記
      → 処理済みの記録（processed.json）に残す

使い方:
  python invoice_reader.py                      # sample_invoices/ を処理 → output/invoices.csv
  python invoice_reader.py 入力フォルダ -o 出力フォルダ
  python invoice_reader.py --force              # 処理済みも、もう一度処理する

AI の呼び出し方（自動で切り替え）:
  環境変数 ANTHROPIC_API_KEY があれば Anthropic API（構造化出力）
  なければ Claude Code の CLI（claude -p）。--backend api / cli で強制もできる。
使うモデルは環境変数 CLAUDE_MODEL で変えられる。
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date, datetime

import pymupdf

# 使うモデルの ID。変えたいときは環境変数 CLAUDE_MODEL で上書きする
DEFAULT_MODEL = "claude-sonnet-5-5"
MODEL = os.environ.get("CLAUDE_MODEL", DEFAULT_MODEL)

# ---------------------------------------------------------------------------
# AI に答えさせる形（JSON Schema）。API でも CLI でも同じものを使う
# 値が書かれていない項目は、推測せず null にさせるのが大事（検証で「欠け」として拾える）
# ---------------------------------------------------------------------------
INT_OR_NULL = {"type": ["integer", "null"]}
STR_OR_NULL = {"type": ["string", "null"]}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "issuer", "invoice_number", "issue_date", "due_date", "subtotal",
        "tax_8", "tax_10", "total", "bank_account", "line_items",
    ],
    "properties": {
        "issuer": {**STR_OR_NULL, "description": "請求元の会社名（請求を出している側）"},
        "invoice_number": {**STR_OR_NULL, "description": "請求書番号。書かれたとおりに"},
        "issue_date": {**STR_OR_NULL, "description": "発行日。YYYY-MM-DD に直す（和暦は西暦に）"},
        "due_date": {**STR_OR_NULL, "description": "支払期限。YYYY-MM-DD。具体的な日付が無ければ null"},
        "subtotal": {**INT_OR_NULL, "description": "税抜の小計（円）"},
        "tax_8": {**INT_OR_NULL, "description": "税率8%の消費税額（円）。8%の取引が無ければ 0"},
        "tax_10": {**INT_OR_NULL, "description": "税率10%の消費税額（円）。10%の取引が無ければ 0"},
        "total": {**INT_OR_NULL, "description": "請求書に書かれている請求合計（円）。計算し直さず、書かれた数字"},
        "bank_account": {**STR_OR_NULL, "description": "振込先（銀行名・支店・口座種別・番号・名義）を1行で"},
        "line_items": {
            "type": "array",
            "description": "明細の行。品名と、税抜の金額",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "amount"],
                "properties": {"name": {"type": "string"}, "amount": INT_OR_NULL},
            },
        },
    },
}

PROMPT = """次は請求書PDFから取り出した文字です。項目を読み取って、指定の JSON だけで答えてください。
決まり:
- 書かれていない項目は推測せず null にする。計算で補わない。
- 金額は円の整数（カンマや円記号なし）。
- 日付は YYYY-MM-DD（令和8年 = 2026年）。
- total は請求書に印字された請求額をそのまま。足し算の結果ではない。
- 請求元は請求を出している会社（宛名の会社ではない）。

--- 請求書の文字 ---
{text}
"""


# ---------------------------------------------------------------------------
# AI の呼び出し（2通り）
# ---------------------------------------------------------------------------
def ask_cli(text):
    """Claude Code の CLI で答えさせる。API キー不要（ログイン済みの Claude Code を使う）。"""
    cmd = [
        "claude", "-p", "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA),
        "--model", MODEL,
        "--tools", "",                 # ファイルやWebを触らせない
        "--no-session-persistence",
        "--disable-slash-commands",
    ]
    # 作業フォルダの設定ファイルを拾わないよう、空の一時フォルダで動かす
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run(
            cmd, input=PROMPT.format(text=text), capture_output=True, text=True,
            encoding="utf-8", cwd=tmp, timeout=300, shell=(os.name == "nt"),
        )
    if r.returncode != 0:
        raise RuntimeError(f"claude CLI が失敗: {(r.stderr or r.stdout)[:300]}")
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError(f"claude CLI のエラー: {str(out.get('result'))[:300]}")
    data = out.get("structured_output")
    if data is None:  # 念のため: 本文に JSON が入っている場合
        m = re.search(r"\{.*\}", out.get("result", ""), re.S)
        if not m:
            raise RuntimeError("claude CLI の答えに JSON がありません")
        data = json.loads(m.group(0))
    return data


def ask_api(text):
    """Anthropic API（構造化出力）で答えさせる。ANTHROPIC_API_KEY が必要。"""
    body = {
        "model": MODEL,
        "max_tokens": 2000,
        "messages": [{"role": "user", "content": PROMPT.format(text=text)}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as res:
        msg = json.loads(res.read())
    block = next(b for b in msg["content"] if b["type"] == "text")
    return json.loads(block["text"])


# ---------------------------------------------------------------------------
# 検証: AI の答えをそのまま信じない。合わないものは「要確認」の理由にする
# ---------------------------------------------------------------------------
REQUIRED = [
    ("issuer", "請求元"), ("invoice_number", "請求書番号"), ("issue_date", "発行日"),
    ("due_date", "支払期限"), ("subtotal", "小計"), ("total", "合計"), ("bank_account", "振込先"),
]


def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date() if s else None
    except ValueError:
        return None


def digits_in_text(n, text):
    """金額 n が PDF の文字の中に（カンマあり・なしで）出てくるか"""
    flat = text.replace(" ", "")
    return f"{n:,}" in flat or str(n) in flat


def validate(d, text):
    problems = []
    # 1) 必須項目の欠け
    for key, label in REQUIRED:
        if d.get(key) in (None, ""):
            problems.append(f"{label}が読み取れない")
    # 2) 日付の形式と前後
    for key, label in (("issue_date", "発行日"), ("due_date", "支払期限")):
        if d.get(key) and parse_date(d[key]) is None:
            problems.append(f"{label}が日付の形式でない({d[key]})")
    di, dd = parse_date(d.get("issue_date")), parse_date(d.get("due_date"))
    if di and dd and dd < di:
        problems.append("支払期限が発行日より前")
    if di and not (2000 <= di.year <= date.today().year + 1):
        problems.append(f"発行日の年が不自然({di.year})")
    # 3) 足し算: 小計 + 消費税 = 合計
    sub, t8, t10, tot = d.get("subtotal"), d.get("tax_8") or 0, d.get("tax_10") or 0, d.get("total")
    if sub is not None and tot is not None and sub + t8 + t10 != tot:
        problems.append(f"小計{sub:,}+税{t8 + t10:,}={sub + t8 + t10:,} が合計{tot:,}と合わない")
    # 4) 明細の合計 = 小計
    amounts = [i["amount"] for i in d.get("line_items", [])]
    if not amounts:
        problems.append("明細が読み取れない")
    elif None in amounts:
        problems.append("金額が読めない明細がある")
    elif sub is not None and sum(amounts) != sub:
        problems.append(f"明細の合計{sum(amounts):,}が小計{sub:,}と合わない")
    # 5) AI が数字を作っていないか: PDF の文字に無い数字は疑う
    for key, label in (("subtotal", "小計"), ("total", "合計"), ("tax_8", "消費税8%"), ("tax_10", "消費税10%")):
        v = d.get(key)
        if v and not digits_in_text(v, text):
            problems.append(f"{label}の{v:,}がPDFの文字に見つからない")
    inv = d.get("invoice_number")
    if inv and inv.replace(" ", "") not in text.replace(" ", ""):
        problems.append("請求書番号がPDFの文字に見つからない")
    return problems


# ---------------------------------------------------------------------------
# CSV と処理済みの記録
# ---------------------------------------------------------------------------
CSV_HEADER = [
    "ファイル名", "請求元", "請求書番号", "発行日", "支払期限", "小計",
    "消費税8%", "消費税10%", "合計", "振込先", "明細の行数", "要確認", "要確認の理由", "処理日時",
]


def append_csv(path, row):
    new = not os.path.exists(path)
    # 新規は BOM つき UTF-8（Excel でそのまま開ける）。追記のときは BOM を足さない
    with open(path, "w" if new else "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(CSV_HEADER)
        w.writerow(row)


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load_record(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_record(path, rec):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)


def pdf_text(path):
    with pymupdf.open(path) as doc:
        return "\n".join(p.get_text() for p in doc)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="請求書PDFを読み取ってCSVに転記する")
    ap.add_argument("input", nargs="?", default="sample_invoices", help="PDF のフォルダ")
    ap.add_argument("-o", "--output", default="output", help="出力フォルダ（invoices.csv と processed.json ができる）")
    ap.add_argument("--backend", choices=["auto", "cli", "api"], default="auto")
    ap.add_argument("--force", action="store_true", help="処理済みのPDFも、もう一度処理する")
    args = ap.parse_args()

    backend = args.backend
    if backend == "auto":
        backend = "api" if os.environ.get("ANTHROPIC_API_KEY") else "cli"
    ask = ask_api if backend == "api" else ask_cli
    print(f"AI の呼び出し方: {backend} / モデル: {MODEL}")

    os.makedirs(args.output, exist_ok=True)
    csv_path = os.path.join(args.output, "invoices.csv")
    rec_path = os.path.join(args.output, "processed.json")
    record = load_record(rec_path)

    pdfs = sorted(f for f in os.listdir(args.input) if f.lower().endswith(".pdf"))
    done = review = failed = skipped = 0
    for name in pdfs:
        path = os.path.join(args.input, name)
        h = file_hash(path)
        if h in record and not args.force:
            print(f"- {name}: 処理済みなのでスキップ")
            skipped += 1
            continue
        try:
            text = pdf_text(path)
            if len(text.strip()) < 20:  # 画像だけの PDF など。文字が取れないものは人に回す
                raise RuntimeError("PDFから文字が取れない（スキャン画像の可能性）")
            d = ask(text)
        except Exception as e:  # 失敗したものは記録せず、次の実行でやり直せるようにする
            print(f"- {name}: 失敗 {e}", file=sys.stderr)
            failed += 1
            continue
        problems = validate(d, text)
        row = [
            name, d.get("issuer"), d.get("invoice_number"), d.get("issue_date"), d.get("due_date"),
            d.get("subtotal"), d.get("tax_8"), d.get("tax_10"), d.get("total"), d.get("bank_account"),
            len(d.get("line_items", [])), "要確認" if problems else "", " / ".join(problems),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ]
        append_csv(csv_path, row)
        record[h] = {"file": name, "processed_at": row[-1], "needs_review": bool(problems)}
        save_record(rec_path, record)
        done += 1
        review += bool(problems)
        print(f"- {name}: {'要確認 → ' + ' / '.join(problems) if problems else 'OK'}")

    print(f"完了: 転記{done}件（うち要確認{review}件）、スキップ{skipped}件、失敗{failed}件 → {csv_path}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
