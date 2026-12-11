"""OpenAI vision test: can a mini model (a) read what a scan means and (b) give usable boxes?

Skips cleanly (exit 0) when no OPENAI_API_KEY is in the environment or in Karim/.env.
Kept small on purpose: 3 scans, 1 request each, mini model, prints tokens and cost.

    python -I openai_vision_test.py            # default 3 scans
    OPENAI_VISION_MODEL=gpt-4.1-mini python -I openai_vision_test.py <img> ...

Compares each model box with the Apple Vision OCR box for the same text (IoU):
IoU >= 0.5 counts as a usable highlight.
"""
import base64, json, os, re, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]          # repo root
SCANS = ROOT / "Karim/data/raw/acme-data/acme/receiving/PLT-HAM"
DEFAULT = ["20261209_WZ-261208-286.jpg", "20261208_SN-261102-355.jpg", "20261211_DN-261103-109.jpg"]
MODEL = os.environ.get("OPENAI_VISION_MODEL", "gpt-4.1-mini")
# USD per 1M tokens (input, output). Check https://openai.com/api/pricing before trusting these.
PRICES = {"gpt-4.1-mini": (0.40, 1.60), "gpt-4.1-nano": (0.10, 0.40), "gpt-5-mini": (0.25, 2.00), "gpt-4o-mini": (0.15, 0.60)}

def api_key():
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    env = ROOT / "Karim/.env"
    if env.exists():
        for line in env.read_text().splitlines():
            m = re.match(r"\s*OPEN_?AI_API_KEY\s*=\s*['\"]?([^'\"\s]+)", line)
            if m:
                return m.group(1)
    return None

key = api_key()
if not key:
    print("SKIP: no OPENAI_API_KEY (env or Karim/.env). Nothing was sent.")
    sys.exit(0)

from openai import OpenAI
client = OpenAI(api_key=key)

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["po_number", "delivery_note", "lines"],
          "properties": {
              "po_number": {"type": ["string", "null"]},
              "delivery_note": {"type": ["string", "null"]},
              "lines": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                        "required": ["material", "quantity_text", "quantity", "crossed_out", "handwritten", "bbox_norm"],
                        "properties": {
                            "material": {"type": "string"},
                            "quantity_text": {"type": "string", "description": "exactly as written on the page"},
                            "quantity": {"type": "number"},
                            "crossed_out": {"type": "boolean"},
                            "handwritten": {"type": "boolean"},
                            "bbox_norm": {"type": "array", "items": {"type": "number"},
                                          "description": "[x0,y0,x1,y1] of quantity_text as fractions of image width/height, origin top-left"}}}}}}
PROMPT = ("This is a scanned delivery note received at a plant. List EVERY quantity written for each material, "
          "including printed numbers that were crossed out and handwritten corrections. Mark each as crossed_out / handwritten. "
          "Give the box of each quantity text.")

def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy; u = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / u if u > 0 else 0.0

sys.path.insert(0, str(pathlib.Path(__file__).parent))
try:
    from locate import locate     # Apple Vision reference boxes (macOS)
except Exception:
    locate = None

files = sys.argv[1:] or [str(SCANS / f) for f in DEFAULT]
total = 0.0
for f in files:
    b64 = base64.b64encode(open(f, "rb").read()).decode()
    mime = "image/png" if f.lower().endswith(".png") else "image/jpeg"
    r = client.responses.create(
        model=MODEL,
        input=[{"role": "user", "content": [
            {"type": "input_text", "text": PROMPT},
            {"type": "input_image", "image_url": f"data:{mime};base64,{b64}", "detail": "high"}]}],
        text={"format": {"type": "json_schema", "name": "delivery_note", "schema": SCHEMA, "strict": True}})
    data = json.loads(r.output_text)
    pin, pout = PRICES.get(MODEL, (0, 0))
    cost = r.usage.input_tokens / 1e6 * pin + r.usage.output_tokens / 1e6 * pout
    total += cost
    print(f"\n== {os.path.basename(f)}  model={MODEL}  in={r.usage.input_tokens} out={r.usage.output_tokens} tok  ≈ ${cost:.4f}")
    print(f"   PO {data['po_number']}  DN {data['delivery_note']}")
    for ln in data["lines"]:
        ref = locate(f, ln["quantity_text"]) if locate else []
        score = f"IoU vs OCR {iou(ln['bbox_norm'], ref[0]['bbox_norm']):.2f}" if ref else "no OCR reference"
        print(f"   {ln['material']:<14} '{ln['quantity_text']}' = {ln['quantity']:,.0f}  crossed_out={ln['crossed_out']} "
              f"handwritten={ln['handwritten']}  box={[round(v,3) for v in ln['bbox_norm']]}  {score}")
print(f"\nTotal ≈ ${total:.4f} for {len(files)} pages")
