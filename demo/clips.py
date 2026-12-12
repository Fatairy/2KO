"""Quick takes of the demo clips (draft quality, fast to re-run).

    uv run -q --with playwright==1.63.0 python demo/clips.py p1b p2 p3     # or: all
Writes demo/out/<clip>.mp4. Needs the frontend on 5173 (backend 8010).
Never presses Approve & send: nothing is mailed. "Ask the supplier" only makes a draft;
scripts/demo_reset.sh clears it.
"""
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
# Pillar 2 runs on the demo copy (demo-waiting-backend 8011 + demo-frontend 5176): the real mail sent for
# PO 4500318980/1 on 12 Dec, frozen before its reply came in, so the mail icon shows "waiting for a reply".
WAITING = "http://127.0.0.1:5176"
OUT = Path("demo/out")
W, H = 1920, 1080
CURSOR = (Path(__file__).parent / "pillar1.py").read_text().split('CURSOR = """')[1].split('"""')[0]


class Take:
    def __init__(self, page):
        self.page = page

    def btn(self, name, exact=True):
        return self.page.get_by_role("button", name=name, exact=exact)

    def dbtn(self, name, exact=False):
        """A button inside the open problem drawer (pins on the timeline share its words)."""
        return self.page.locator(".tlm-drawer.on").get_by_role("button", name=name, exact=exact)

    def glide(self, loc, steps=18, pause=0.6):
        loc = loc.first
        loc.scroll_into_view_if_needed()
        b = loc.bounding_box()
        self.page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=steps)
        self.page.wait_for_timeout(pause * 1000)

    def click(self, loc, pause=1.5):
        self.glide(loc, pause=0.25)
        self.page.mouse.down()
        self.page.mouse.up()
        self.page.wait_for_timeout(pause * 1000)

    def wait(self, s):
        self.page.wait_for_timeout(s * 1000)

    def close_drawer(self):
        self.page.keyboard.press("Escape")
        self.wait(0.8)


# ------------------------------------------------------------------ the clips

def p1b(t: Take):
    """Pillar 1 opener and action: Pumps shows the line at risk -> the part -> the drafted mail."""
    t.page.goto(BASE + "/#/pumps")
    t.wait(2)
    t.glide(t.page.get_by_text("of 12,800 confirmed"), pause=1.5)
    for name in ["Installation Leaflet", "Rotor", "Shipping Carton"]:  # the covered parts, green
        t.glide(t.page.get_by_role("link", name=name).first, pause=0.5)
    t.glide(t.page.locator("text=We 23").last, pause=1.5)  # the amber day
    t.click(t.page.get_by_role("link", name="Pump Housing").first, pause=2.5)
    t.page.goto(BASE + "/#/parts?all=1")
    t.page.get_by_text("Parts timeline").wait_for()
    t.wait(1)
    t.click(t.btn("Pump Housing"), pause=1.2)
    t.click(t.btn("Unconfirmed shipment · SHP-04243", exact=False).last, pause=2.5)
    t.click(t.dbtn("Ask Dongguan"), pause=0.5)  # makes a draft, sends nothing
    t.dbtn("Approve & send").first.wait_for(timeout=60000)  # the AI draft takes a few seconds
    t.wait(2.5)
    t.glide(t.dbtn("Approve & send"), pause=2.5)  # hover only


def p2(t: Take):
    """Pillar 2: sources disagree (SAP vs supplier OC), then a mistake on a scanned delivery note."""
    t.page.goto(WAITING + "/#/parts?all=1")
    t.page.get_by_text("Parts timeline").wait_for()
    t.wait(1.5)
    mail = t.page.locator("button.tlm-qm.mail").first   # mail sent, waiting for the reply
    t.glide(mail, pause=2)
    t.click(mail, pause=2.5)
    t.click(t.dbtn("SAP 2027-01-25"), pause=2.5)          # SAP row opens
    t.click(t.dbtn("Supplier OC 2027-02-01"), pause=3.5)   # the PDF with the box
    t.glide(t.dbtn("Use SAP value"), pause=1)
    t.glide(t.dbtn("Use supplier value"), pause=1)
    t.glide(t.page.locator(".tlm-drawer.on").get_by_text("Sent · waiting for a reply", exact=False), pause=2.5)
    t.close_drawer()
    t.click(t.btn("HV Warning Label Set"), pause=1.2)
    t.click(t.btn("Sources disagree · WZ-261208-286", exact=False), pause=3.5)
    t.click(t.dbtn("SAP goods receipt"), pause=2.5)   # SAP's goods receipt row
    t.click(t.dbtn("Delivery note"), pause=4)   # the scan: 80,000 crossed out, 8,000 written in
    t.glide(t.dbtn("Use SAP value"), pause=2)


def p3(t: Take):
    """Pillar 3: every number opens its source."""
    t.page.goto(BASE + "/#/parts?all=1")
    t.page.get_by_text("Parts timeline").wait_for()
    t.wait(1.5)
    t.click(t.btn("In stock 69k"), pause=3)
    t.close_drawer()
    t.click(t.btn("SHP-04237 60k"), pause=3)
    t.close_drawer()
    t.click(t.btn("Sources disagree · 4500318980/1", exact=False), pause=2)
    t.click(t.dbtn("Supplier OC 2027-02-01"), pause=3.5)
    t.close_drawer()
    t.click(t.btn("5.7k/day · 69k usable"), pause=3)


CLIPS = {"p1b": p1b, "p2": p2, "p3": p3}


def record(name, fn):
    raw = OUT / "raw" / name
    shutil.rmtree(raw, ignore_errors=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(raw),
                                  record_video_size={"width": W, "height": H})
        ctx.add_init_script(CURSOR)
        page = ctx.new_page()
        page.mouse.move(W / 2, H - 80)
        try:
            fn(Take(page))
        except Exception as exc:  # keep what was recorded; say where it stopped
            print(f"{name}: stopped early: {str(exc).splitlines()[0]}")
            page.screenshot(path=str(OUT / f"{name}-error.png"))
        video = page.video.path()
        ctx.close()
        browser.close()
    mp4 = OUT / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "24", "-r", "30", str(mp4)], check=True)
    print("video:", mp4)


if __name__ == "__main__":
    names = list(CLIPS) if sys.argv[1:] in ([], ["all"]) else sys.argv[1:]
    for n in names:
        record(n, CLIPS[n])
