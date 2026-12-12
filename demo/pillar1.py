"""Quick take of pillar 1 (timeline: see a shortage early).

Draft quality on purpose: fast to re-run, no polish. Run from the repo root:
    uv run --with playwright==1.63.0 python demo/pillar1.py
(1.63.0 matches the Chromium already in ~/Library/Caches/ms-playwright.)
Needs the frontend on http://127.0.0.1:5173 and the backend on 8010.
Writes demo/out/pillar1.mp4. Clicks nothing that sends mail.
"""
import shutil
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:5173/#/parts?all=1"  # all=1: start with all parts shown
OUT = Path("demo/out")
W, H = 1920, 1080

# A fake cursor: Playwright has no visible mouse, so draw one that follows mousemove,
# with a ring on each click.
CURSOR = """
window.addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:99999;pointer-events:none;width:22px;height:22px;'
    + 'margin:-3px 0 0 -3px;left:-50px;top:-50px;transition:transform .1s';
  c.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M3 2l7 19 2.5-7.5L20 11z" '
    + 'fill="#111" stroke="#fff" stroke-width="1.5"/></svg>';
  document.body.appendChild(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', e => {
    c.style.transform = 'scale(.8)';
    const r = document.createElement('div');
    r.style.cssText = `position:fixed;z-index:99998;pointer-events:none;left:${e.clientX-18}px;top:${e.clientY-18}px;`
      + 'width:36px;height:36px;border-radius:50%;border:3px solid #f59e0b;opacity:1;transition:all .5s';
    document.body.appendChild(r);
    requestAnimationFrame(() => { r.style.transform = 'scale(1.8)'; r.style.opacity = '0'; });
    setTimeout(() => r.remove(), 600);
  }, true);
  addEventListener('mouseup', () => { c.style.transform = ''; }, true);
});
"""


def glide(page, loc, steps=35, pause=0.8):
    """Move the cursor smoothly to the centre of an element, then wait."""
    loc.scroll_into_view_if_needed()
    b = loc.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=steps)
    page.wait_for_timeout(pause * 1000)


def click(page, loc, pause=1.5):
    glide(page, loc, pause=0.4)
    page.mouse.down()
    page.mouse.up()
    page.wait_for_timeout(pause * 1000)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H},
                                  record_video_dir=str(OUT / "raw"), record_video_size={"width": W, "height": H})
        ctx.add_init_script(CURSOR)
        page = ctx.new_page()
        page.goto(URL)
        page.get_by_text("Parts timeline").wait_for()
        page.mouse.move(W / 2, H - 80)
        page.wait_for_timeout(1500)

        btn = lambda name: page.get_by_role("button", name=name, exact=True)

        # 1. Every part on one screen (the page opens like this).
        page.wait_for_timeout(1000)

        # 2. Glide along the green row of the first part: covered every day.
        ticks = btn("✓")
        glide(page, ticks.nth(0), pause=0.2)
        glide(page, ticks.nth(7), steps=60, pause=1.0)

        # 3. Ten days out, Pump Housing is not sure: hover the marked day (Wed 23).
        q = page.locator(".tlm-rq.risk").first
        glide(page, q, pause=2.5)

        # 4. Open Pump Housing: it hangs on one shipment.
        click(page, btn("Pump Housing"), pause=1.5)
        chip = page.get_by_role("button", name="SHP-04243 35k")
        glide(page, chip, pause=2.0)

        # 5. The pin says why: at port, no dock date. Open it.
        pin = page.get_by_role("button", name="Unconfirmed shipment · SHP-04243", exact=False).last
        click(page, pin, pause=3.5)
        page.screenshot(path=str(OUT / "pillar1-end.png"))

        video = page.video.path()
        ctx.close()
        browser.close()

    mp4 = OUT / "pillar1.mp4"
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "26", str(mp4)], check=True)
        print("video:", mp4)
    else:
        print("video:", video)


if __name__ == "__main__":
    main()
