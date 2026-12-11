"""Local Qwen2.5-VL grounding test via mlx-vlm. Prints raw answer + timing.
Usage: python -I qwen_ground.py <model> <img> [...]"""
import sys, time
from mlx_vlm import load, generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config

model_id, imgs = sys.argv[1], sys.argv[2:]
t = time.time()
model, processor = load(model_id)
config = load_config(model_id)
print(f"load {time.time()-t:.1f}s", flush=True)
q = ("Find every quantity number in the table of this delivery note, including crossed-out printed numbers and "
     "handwritten corrections. Output JSON list: [{\"text\":..., \"crossed_out\":bool, \"handwritten\":bool, \"bbox_2d\":[x1,y1,x2,y2]}].")
for img in imgs:
    prompt = apply_chat_template(processor, config, q, num_images=1)
    t = time.time()
    out = generate(model, processor, prompt, [img], max_tokens=300, verbose=False)
    text = getattr(out, "text", out)
    print(f"\n== {img.split('/')[-1]}  {time.time()-t:.1f}s\n{text}", flush=True)
