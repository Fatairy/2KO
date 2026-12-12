"""Render the real Acme pages the design prototype shows, into a git-ignored folder.

Usage: python -I render_pages.py <ACME_DATA_DIR> <OUT_DIR>   (needs pymupdf)
Acme data stays local: OUT_DIR must stay git-ignored.
"""
import pymupdf, sys, json, shutil, os
D, OUT = sys.argv[1], sys.argv[2]
docs = {
 "oc-4500318980": ("suppliers/SUP-0010_Hwaseong_Electronics/order_confirmations/OA26312573_4500318980.pdf", ["2027-02-01","OA26312573"]),
 "oc-4500318726": ("suppliers/SUP-0011_Boise_Semi/order_confirmations/OA25451443_4500318726.pdf", ["2026-01-19"]),
 "oc-4500318822": ("suppliers/SUP-0028_Karton_Nowak/order_confirmations/OA26467474_4500318822.pdf", ["2026-05-18"]),
 "oc-dongguan-revc": ("suppliers/SUP-0019_Dongguan_Precision_Housings/order_confirmations/OA26184988_4500318984.pdf", ["rev. C","2026-08-07"]),
 "inspection-5000413585": ("acme/receiving/PLT-HAM/inspection_report_5000413585.pdf", ["Lot does not meet AQL","unrestricted","9 of 125"]),
 "pp07": ("acme/context/approval_policy_PP-07.pdf", ["Conditional releases are limited to 90 days","awaiting approval"]),
 "notice-karton": ("suppliers/SUP-0028_Karton_Nowak/notices/Zawiadomienie_przestoj_techniczny_2026-12.pdf", ["14:00","09:00"]),
 "oc-dongguan-price": ("suppliers/SUP-0019_Dongguan_Precision_Housings/order_confirmations/OA26999440_4500318960.pdf", ["6.46"]),
}
boxes = {}
for key,(rel,needles) in docs.items():
    doc = pymupdf.open(os.path.join(D,rel)); pg = doc[0]
    pg.get_pixmap(dpi=110).save(f"{OUT}/{key}.png")
    W,H = pg.rect.width, pg.rect.height
    boxes[key] = {n:[[round(r.x0/W,4),round(r.y0/H,4),round(r.x1/W,4),round(r.y1/H,4)] for r in pg.search_for(n)] for n in needles}
for img in ["20261209_WZ-261208-286.jpg","20261208_SN-261102-355.jpg"]:
    shutil.copy(os.path.join(D,"acme/receiving/PLT-HAM",img), f"{OUT}/{img}")
print(json.dumps(boxes, indent=0))
