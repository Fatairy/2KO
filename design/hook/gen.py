"""Generate the hook scenes from the two reference images (character sheet + scene 1).

Usage: .venv/bin/python design/hook/gen.py [scene ...]   (default: all of 2 3 4)
Reads OPENAI_API_KEY from the environment; never prints it.
"""
import base64
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

HERE = Path(__file__).parent
MODEL = "gpt-image-2"
REFS = [HERE / "ref-a.png", HERE / "ref-b.png"]

STYLE = (
    "Use the attached images as the exact style and character reference. Same man: messy black hair, "
    "light blue shirt with rolled sleeves, navy lanyard, tired eyes, very expressive face. Same flat, "
    "hand-drawn 2D animation style, navy night palette, cool blue screen light, subtle paper grain. "
    "No text, letters, numbers or logos anywhere in the image. Wide 16:9 framing; keep the top third "
    "calm and simple so a caption can sit there."
)

SCENES = {
    "2": "Scene: exhausting. Late at night he is slumped over his desk, cheek almost on the keyboard of "
         "an open laptop, eyes half closed, completely drained. The laptop is seen from the BACK: we only see "
         "the lid and its blue glow on his face, never the screen content. Four empty coffee mugs and messy "
         "stacks of paper around him. A wall clock behind him shows nearly 2 o'clock.",
    "3": "Scene: lonely and secretive. A large dark open-plan office at night, rows of empty desks and chairs "
         "fading into darkness. Medium shot: he sits alone at the only lit desk and fills about a third of the "
         "frame, face clearly readable. He is NOT tired: he is alert, hunched close to the laptop, eyes wide and "
         "glancing sideways to check nobody is around, a guilty, sheepish half-smile, like someone doing "
         "something he shouldn't. The laptop is seen from the BACK, only its blue glow lights his face; never "
         "show the screen content.",
    "4": "Scene: antisocial, cancelling plans. Office at night. On the left, an open doorway with warm amber "
         "light from the corridor; three cheerful colleagues in coats and scarves, one waving him to come out "
         "for drinks. On the right he stays at his desk, half-turned toward them, one hand pushing his laptop "
         "screen almost shut, guilty forced smile, the other hand raised as if saying 'you go ahead, I'll stay'. "
         "Strong contrast: warm amber doorway versus his cold blue desk.",
}


def gen(client: OpenAI, key: str) -> Path:
    files = [open(p, "rb") for p in REFS]
    try:
        r = client.images.edit(model=MODEL, image=files, prompt=f"{STYLE}\n\n{SCENES[key]}",
                               size="1536x1024", quality="medium", n=1)
    finally:
        for f in files:
            f.close()
    out = HERE / f"scene-{key}.png"
    n = 1
    while out.exists():  # never overwrite an earlier take
        n += 1
        out = HERE / f"scene-{key}-v{n}.png"
    out.write_bytes(base64.b64decode(r.data[0].b64_json))
    return out


if __name__ == "__main__":
    keys = sys.argv[1:] or list(SCENES)
    client = OpenAI()
    with ThreadPoolExecutor(len(keys)) as ex:
        for k, path in zip(keys, ex.map(lambda k: gen(client, k), keys)):
            print(k, path)
