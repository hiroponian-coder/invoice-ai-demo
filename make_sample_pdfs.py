"""架空の請求書 PDF を4枚作る（デモ用）。

会社名・住所・電話・口座はすべて架空。実在のものとは関係がありません。
実行: python make_sample_pdfs.py  → sample_invoices/ に PDF ができる。

書式を変えた4種類:
  01 標準的な書式（税10%のみ）
  02 書式違い（和暦、税込表示、縦に並べたレイアウト）
  03 税率8%と10%が混じる（軽減税率の※つき）
  04 読み取りにくい（表が崩れている、備考欄に金額、値引きで合計が合わない、支払期限なし）
"""
import os
import pymupdf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_invoices")
os.makedirs(OUT, exist_ok=True)

# 日本語フォント（Windows に入っているもの）。なければ PyMuPDF 内蔵の日本語フォントで代用
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\BIZ-UDGothicR.ttc",
    r"C:\Windows\Fonts\meiryo.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
]
FONT_FILE = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
FONT = pymupdf.Font(fontfile=FONT_FILE) if FONT_FILE else pymupdf.Font("japan")


class Sheet:
    """A4 1枚に文字と線を置くだけの小さな道具。座標は左上が (0,0)、単位は pt。"""

    def __init__(self):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=595, height=842)
        if FONT_FILE:
            self.page.insert_font(fontname="jp", fontfile=FONT_FILE)
        else:
            self.page.insert_font(fontname="jp", fontbuffer=FONT.buffer)

    def text(self, x, y, s, size=10, align="l"):
        w = FONT.text_length(s, fontsize=size)
        if align == "r":
            x -= w
        elif align == "c":
            x -= w / 2
        self.page.insert_text((x, y), s, fontname="jp", fontsize=size)

    def line(self, x1, y1, x2, y2, width=0.6):
        self.page.draw_line((x1, y1), (x2, y2), width=width)

    def rect(self, x1, y1, x2, y2, width=0.6, fill=None):
        self.page.draw_rect((x1, y1, x2, y2), width=width, fill=fill)

    def save(self, name):
        self.doc.save(os.path.join(OUT, name))
        self.doc.close()


def yen(n):
    return f"{n:,}"


def footer(s, y=800):
    s.text(297, y, "※この請求書は架空のサンプルです。会社名・住所・口座などはすべて架空で、実在のものとは関係ありません。", 7, "c")


# ---------------------------------------------------------------- 01 標準
def invoice_01():
    s = Sheet()
    s.text(297, 70, "請 求 書", 22, "c")
    s.text(60, 120, "株式会社デモ受注 御中", 13)
    s.line(60, 126, 300, 126)
    s.text(60, 150, "下記のとおりご請求申し上げます。", 9)
    s.text(380, 100, "請求書番号: INV-2026-0101", 9)
    s.text(380, 115, "発行日: 2026年11月5日", 9)
    s.text(380, 130, "支払期限: 2026年12月5日", 9)
    s.text(380, 160, "架空デザイン株式会社", 11)
    s.text(380, 175, "〒000-0000 架空県サンプル市見本町1-2-3", 8)
    s.text(380, 188, "TEL 000-0000-0000", 8)
    s.text(380, 201, "登録番号 T0000000000000", 8)
    s.rect(60, 215, 300, 250)
    s.text(70, 238, "ご請求金額", 10)
    s.text(290, 240, f"¥{yen(220000)}", 15, "r")
    # 明細表
    y = 290
    s.rect(60, y, 535, y + 22, fill=(0.9, 0.9, 0.9))
    s.text(65, y + 15, "品名", 9)
    s.text(375, y + 15, "数量", 9, "r")
    s.text(445, y + 15, "単価", 9, "r")
    s.text(530, y + 15, "金額(税抜)", 9, "r")
    rows = [("Webサイトデザイン費", 1, 150000), ("バナー画像制作", 5, 8000), ("11月分 サイト保守", 1, 10000)]
    for i, (n, q, p) in enumerate(rows):
        yy = y + 22 + i * 24
        s.rect(60, yy, 535, yy + 24)
        s.text(65, yy + 16, n, 9)
        s.text(375, yy + 16, str(q), 9, "r")
        s.text(445, yy + 16, yen(p), 9, "r")
        s.text(530, yy + 16, yen(q * p), 9, "r")
    ty = y + 22 + len(rows) * 24 + 20
    for i, (k, v) in enumerate([("小計", 200000), ("消費税(10%)", 20000), ("合計", 220000)]):
        s.text(450, ty + i * 18, k, 10, "r")
        s.text(530, ty + i * 18, f"¥{yen(v)}", 10, "r")
    s.text(60, ty + 80, "【お振込先】", 10)
    s.text(60, ty + 96, "サンプル銀行 見本支店 普通 0000001", 9)
    s.text(60, ty + 110, "口座名義: カ)アカクデザイン", 9)
    s.text(60, ty + 124, "※振込手数料はお客様のご負担でお願いいたします。", 8)
    footer(s)
    s.save("01_架空デザイン_標準.pdf")


# ---------------------------------------------------------------- 02 書式違い
def invoice_02():
    s = Sheet()
    s.rect(0, 0, 595, 60, fill=(0.15, 0.3, 0.5))
    s.page.insert_text((40, 40), "ご請求書 / INVOICE", fontname="jp", fontsize=20, color=(1, 1, 1))
    s.text(40, 100, "ダミー運送有限会社", 14)
    s.text(40, 116, "架空県テスト市配送町4-5-6 / 電話 000-111-2222", 8)
    s.text(40, 128, "適格請求書発行事業者番号 T0000000000001", 8)
    s.text(40, 170, "宛先: 有限会社ミホン商店 様", 11)
    s.text(40, 200, "書類番号 ........ No.2026-11-0087", 10)
    s.text(40, 216, "作成日 ........... 令和8年11月30日", 10)
    s.text(40, 232, "お支払い期日 ..... 令和8年12月28日", 10)
    s.rect(330, 160, 555, 240, fill=(0.95, 0.97, 1.0))
    s.text(340, 182, "ご請求金額（税込）", 10)
    s.text(545, 222, f"¥{yen(54450)}", 20, "r")
    s.text(40, 280, "■ ご利用内容", 11)
    items = [("定期配送 11月分（週2回）", 30000), ("冷蔵便オプション", 12000), ("梱包資材費", 7500)]
    for i, (n, v) in enumerate(items):
        y = 305 + i * 20
        s.text(50, y, f"・{n}", 10)
        s.text(400, y, f"{yen(v)} 円", 10, "r")
    s.line(40, 372, 420, 372)
    s.text(50, 392, "税抜合計", 10)
    s.text(400, 392, "49,500 円", 10, "r")
    s.text(50, 410, "10%対象 消費税", 10)
    s.text(400, 410, "4,950 円", 10, "r")
    s.text(50, 430, "お支払い合計", 11)
    s.text(400, 430, "54,450 円", 11, "r")
    s.text(40, 490, "◆お振込み先", 10)
    s.text(50, 508, "テスト信用金庫 配送支店（店番000） 当座 0000002", 9)
    s.text(50, 522, "名義: ユ)ダミーウンソウ", 9)
    s.text(40, 570, "備考: 12月分は12月25日に締め、翌月初に請求いたします。", 8)
    footer(s)
    s.save("02_ダミー運送_書式違い.pdf")


# ---------------------------------------------------------------- 03 税率混在
def invoice_03():
    s = Sheet()
    s.text(60, 70, "請求書（兼 納品書）", 18)
    s.text(60, 110, "株式会社デモ受注 様", 12)
    s.text(380, 85, "No. FD-26-1130", 9)
    s.text(380, 100, "発行日 2026/11/30", 9)
    s.text(380, 115, "お支払期限 2026/12/25", 9)
    s.text(380, 145, "テスト食品株式会社", 11)
    s.text(380, 160, "架空県ダミー市食品通り7-8-9", 8)
    s.text(380, 173, "TEL 000-222-3333  登録番号 T0000000000002", 8)
    y = 230
    s.rect(60, y, 535, y + 22, fill=(0.9, 0.9, 0.9))
    s.text(65, y + 15, "品名", 9)
    s.text(330, y + 15, "数量", 9, "r")
    s.text(400, y + 15, "単価", 9, "r")
    s.text(450, y + 15, "税率", 9, "r")
    s.text(530, y + 15, "金額(税抜)", 9, "r")
    rows = [
        ("※ 米（10kg袋）", 10, 3000, "8%"),
        ("※ 惣菜セット", 5, 4000, "8%"),
        ("紙皿・容器セット", 10, 1500, "10%"),
        ("配送手数料", 1, 5000, "10%"),
    ]
    for i, (n, q, p, r) in enumerate(rows):
        yy = y + 22 + i * 24
        s.rect(60, yy, 535, yy + 24)
        s.text(65, yy + 16, n, 9)
        s.text(330, yy + 16, str(q), 9, "r")
        s.text(400, yy + 16, yen(p), 9, "r")
        s.text(450, yy + 16, r, 9, "r")
        s.text(530, yy + 16, yen(q * p), 9, "r")
    ty = y + 22 + len(rows) * 24 + 12
    s.text(60, ty, "※は軽減税率（8%）対象品目です。", 8)
    lines = [
        ("8%対象 税抜 50,000円 / 消費税", "4,000"),
        ("10%対象 税抜 20,000円 / 消費税", "2,000"),
        ("小計（税抜）", "70,000"),
        ("消費税計", "6,000"),
        ("ご請求合計", "76,000"),
    ]
    for i, (k, v) in enumerate(lines):
        s.text(450, ty + 30 + i * 17, k, 9, "r")
        s.text(530, ty + 30 + i * 17, f"¥{v}", 9, "r")
    s.text(60, ty + 140, "お振込先: デモ銀行 食品支店 普通 0000003  名義 テスト食品(カ", 9)
    footer(s)
    s.save("03_テスト食品_税率混在.pdf")


# ---------------------------------------------------------------- 04 読み取りにくい
def invoice_04():
    s = Sheet()
    s.text(60, 70, "御請求書", 18)
    s.text(60, 105, "株式会社デモ受注 行", 11)
    s.text(330, 90, "サンプル設備工業（株）", 11)
    s.text(330, 104, "架空県見本市設備1丁目 0-0", 8)
    s.text(330, 117, "Tel:000-333-4444", 8)
    s.text(330, 140, "請求No SK-2611-A", 9)
    s.text(330, 153, "発行 2026.11.28", 9)
    # 罫線なし、列がずれて重なった表
    y = 200
    s.text(60, y, "内容", 9)
    s.text(300, y, "台数", 9)
    s.text(350, y + 4, "単価", 9)
    s.text(470, y - 3, "金額", 9)
    s.text(60, y + 25, "空調設備 定期点", 9)
    s.text(150, y + 38, "検（事務所棟）", 9)
    s.text(305, y + 27, "3", 9)
    s.text(352, y + 31, "18,000", 9)
    s.text(478, y + 24, "54,000", 9)
    s.text(60, y + 62, "部品交換(フィルタ", 9)
    s.text(140, y + 74, "一式)", 9)
    s.text(355, y + 66, "32,000", 9)
    s.text(500, y + 70, "32,000", 9)
    s.text(60, y + 100, "出張費", 9)
    s.text(300, y + 98, "1", 9)
    s.text(380, y + 103, "8,000    8,000", 9)
    s.line(60, y + 130, 535, y + 128, 0.3)
    s.text(400, y + 150, "小計    94,000", 9)
    s.text(400, y + 166, "消費税10%   9,400", 9)
    s.rect(380, y + 180, 535, y + 208)
    s.text(388, y + 199, "ご請求額  98,400", 11)
    s.text(60, y + 250, "【備考】", 9)
    s.text(60, y + 266, "初回ご利用のため、5,000円を値引きいたしました（上記ご請求額に反映済み）。", 8)
    s.text(60, y + 280, "お支払いは翌月末日までにお願いいたします。", 8)
    s.text(60, y + 294, "お振込先 サンプル銀行 設備支店 普通 0000004 サンプルセツビ(カ", 8)
    footer(s)
    s.save("04_サンプル設備_崩れ表と備考.pdf")


if __name__ == "__main__":
    for f in (invoice_01, invoice_02, invoice_03, invoice_04):
        f()
    print("作成:", sorted(os.listdir(OUT)))
