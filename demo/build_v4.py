"""Build the promo v4 draft: hook + old promo animations + our clips, one voice (verse) throughout.

    .venv/bin/python demo/build_v4.py          # writes demo/out/keel-promo-v4.mp4
Voice lines are cached in demo/out/vo/ (re-voiced only when a line's text changes).
The OpenAI key is read from the repo .env and never printed. Music and sound effects: demo/score_v4.py (old promo's ambient pad and SFX palette).
Timeline and text: demo/TIMELINE.md.
"""
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo" / "out"
VO = OUT / "vo"
PARTS = OUT / "v4-parts"
OLD = Path.home() / "Downloads" / "promo" / "keel-promo-draft.mp4"
HOOK = ROOT / "design" / "hook" / "out" / "hook-verse-stickers.mp4"
CLIP = {n: OUT / f"{n}.mp4" for n in ("pillar1", "p1b", "p2", "p3")}
MODEL = "gpt-4o-mini-tts"
# The hook's voice (verse) hands over to the old promo's narrator (ash, its own instructions).
VOICES = {
    "verse": "Deadpan, warm, slightly amused, like the end of a TV ad. Short and natural.",
    "ash": ("Speak with a calm, crisp, authoritative European B2B product-launch tone—clear, unhurried, "
            "natural phrasing without hype or exclamation. Pronounce 'Keel' cleanly like a ship's keel, "
            "and 'SAP' as S-A-P."),
}
NARRATOR = "ash"
OLD_VO = OLD.parent / "vo"   # the old promo's own clean voice lines, t1.wav .. t14.wav (ash, its pace)
HOOK_CUT = 16.9   # the hook's voice ends at 16.55; PROCUREMENT starts fading at 17.0
LEAD, TAIL = 0.35, 0.55  # silence before and after each line
MAX_SPEED = 1.35  # the most a screen clip is sped up to fit its line

# (picture pieces [(source, in, out)], voice line[, voice]). A piece shorter than its line holds its last frame.
SEGMENTS = [
    ([("hook", HOOK_CUT - 0.05, HOOK_CUT)], "I'll leave you with my colleague.", "verse"),
    ([("old", 0.0, 6.27)], "Every morning starts the same way: detective work."),
    ([("old", 6.27, 13.87)], "Buyers spend two hours cross-checking SAP, their inbox, and PDF order confirmations.", "old:2"),
    ([("old", 13.87, 21.48)], "Logistics planners spend ninety minutes copying carrier ETAs into spreadsheet version thirty-eight.", "old:3"),
    ([("old", 21.48, 31.85)], "Monday's shortage meeting is ninety minutes of six Excel files. As one Head of Procurement told us: I pay negotiators to be secretaries.", "old:4"),
    ([("old", 31.85, 44.25)], "Because nobody owns the hand-over between a supplier's email, a carrier update, and the assembly line, shortages show up on Friday morning, when it's already too late.", "old:5"),
    ([("old", 44.25, 52.0)], "Meet Keel: the proof-backed operations workspace that keeps every part above zero.", "old:6"),
    ([("p1b", 0.0, 11.0)], "Everything in one place: SAP, trackers, confirmations and mail, on one line per part. All green, except one: pump housings, Wednesday the twenty-third."),
    ([("pillar1", 1.0, 18.8)], "Nothing hidden. Ten days out, Keel shows why: the week hangs on one shipment, at port with no dock date. And it shows where that comes from: the exact SAP row."),
    ([("p1b", 16.5, 19.0), ("p1b", 25.0, 33.4)], "One click, and Keel drafts the mail to the supplier. Nothing leaves until you press Approve and send."),
    ([("p2", 0.0, 23.5)], "Sources disagree? Keel doesn't pick one in secret. It shows both claims side by side, each with its source: the SAP row, the box in the supplier's PDF. Not sure? Ask the supplier, and the mail icon tracks the reply."),
    ([("p2", 23.5, 40.8)], "Even mistakes on paper: SAP booked eighty thousand, the delivery note says eight. You decide, and Keel records who, when and why."),
    ([("p3", 0.0, 11.6)], "Hundreds of documents, and every number is traceable: click it, and you see the row or the line it came from. No claim without proof."),
    # What to do next: the old promo's approval loop (draft, approve, reply, before/after, decision)
    ([("old", 97.0, 112.4)], "And every person we interviewed drew the same line: software can prepare the work, but a person presses the button. Keel drafts the supplier chase with the exact order, quantity, and dock date—and waits at one clear approval gate.", "old:10"),
    ([("old", 112.4, 129.0)], "Nothing leaves until the buyer clicks Approve and send. When the supplier replies by email, Keel reads it automatically, parses the new delivery beside the original message, and previews the before-and-after forecast on one chart.", "old:11"),
    ([("old", 129.0, 136.6)], "One final approval lifts the week back above zero and saves who decided, when, and why.", "old:12"),
    # The rest of the product, quickly: Shipments, Contacts with live Gmail threads, History, dark mode
    ([("old", 136.6, 155.6)], "Across Shipments, disputed carrier milestones are flagged automatically. Contacts keeps live Gmail threads next to every order. History gives quality and IT a complete audit trail\u2014and every role can switch cleanly between Harbour Mist and low-glare Dark Mode.", "old:13"),
    ([("old", 156.0, 165.4)], "Every number backed by proof. Every move approved by you. Keel: keep every part above zero.", "old:14"),
]


def run(*args):
    subprocess.run(args, check=True)


def duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def load_env():
    for raw in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def voice(text: str, who: str = NARRATOR) -> Path:
    if who.startswith("old:"):   # the old promo's recording of this line
        return OLD_VO / f"t{who[4:]}.wav"
    instructions = VOICES[who]
    path = VO / f"{hashlib.sha1(f'{who}|{instructions}|{text}'.encode()).hexdigest()[:12]}.wav"
    if not path.exists():
        from openai import OpenAI
        load_env()
        resp = OpenAI().audio.speech.create(model=MODEL, voice=who, input=text, instructions=instructions,
                                            response_format="wav")
        path.write_bytes(resp.content)
        print("voiced:", text[:50])
    return trimmed(path) if who == NARRATOR else path


def trimmed(path: Path) -> Path:
    """Shorten pauses like the old promo did (its generate_vo.trim_silence), so new lines match its pace."""
    out = path.with_name(path.stem + "-trim.wav")
    if not out.exists():
        import sys
        import numpy as np
        sys.path.insert(0, str(OLD_VO))
        from generate_vo import read_wav_bytes, trim_silence, write_wav
        wav48 = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
                                "-f", "wav", "-"], capture_output=True, check=True).stdout
        x, _ = read_wav_bytes(wav48)
        write_wav(out, trim_silence(np.asarray(x)))
    return out


def src(name):
    return {"old": OLD, "hook": HOOK}.get(name) or CLIP[name]


def segment(i, pieces, text, who=NARRATOR) -> Path:
    vo = voice(text, who)
    said = max(LEAD + duration(vo) + TAIL, 2.0)
    pics = sum(b - a for _, a, b in pieces)
    speed = min(max(pics / said, 1.0), MAX_SPEED)   # a long clip plays a bit faster to meet its line...
    total = max(said, pics / speed)                 # ...and what is still longer runs on after the line
    out = PARTS / f"s{i:02d}.mp4"
    inputs, chains = [], []
    for k, (name, a, b) in enumerate(pieces):
        inputs += ["-ss", str(a), "-t", str(b - a), "-i", str(src(name))]
        # the old promo has its old subtitles burned in (they no longer match the voice): blend them out
        clean = ",delogo=x=280:y=988:w=1360:h=72" if name == "old" else ""
        chains.append(f"[{k}:v]fps=30,scale=1920:1080,setsar=1{clean},format=yuv420p,setpts=PTS-STARTPTS[v{k}]")
    n = len(pieces)
    hold = max(0.0, total - pics / speed)
    vcat = "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0,setpts=PTS/{speed:.4f},fps=30,tpad=stop_mode=clone:stop_duration={hold:.3f},trim=0:{total:.3f}[v]"
    audio = f"[{n}:a]aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-18:TP=-2:LRA=7,aresample=48000,adelay={int(LEAD*1000)}|{int(LEAD*1000)},apad,atrim=0:{total:.3f}[a]"
    run("ffmpeg", "-y", "-loglevel", "error", *inputs, "-i", str(vo),
        "-filter_complex", ";".join(chains + [vcat, audio]), "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-r", "30", str(out))
    return out, {"pieces": pieces, "speed": speed}


def main():
    VO.mkdir(parents=True, exist_ok=True)
    PARTS.mkdir(parents=True, exist_ok=True)
    hook = PARTS / "s00-hook.mp4"
    run("ffmpeg", "-y", "-loglevel", "error", "-t", str(HOOK_CUT), "-i", str(HOOK), "-vf", "fps=30,scale=1920:1080,setsar=1,format=yuv420p",
        "-af", "aformat=sample_rates=48000:channel_layouts=stereo", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k", str(hook))
    made = [(hook, {"pieces": [["hook", 0, duration(hook)]], "speed": 1.0})]
    made += [segment(i + 1, *seg) for i, seg in enumerate(SEGMENTS)]
    parts = [m[0] for m in made]
    lst = PARTS / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    final = OUT / "keel-promo-v4.mp4"
    joined = PARTS / "joined.mp4"
    run("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined))
    times, t = [], 0.0
    for p, info in made:
        times.append({"part": p.name, "start": round(t, 3), **info})
        t += duration(p)
    (OUT / "keel-promo-v4.times.json").write_text(json.dumps({"dur": t, "parts": times}, indent=1))
    voice_wav = PARTS / "voice.wav"
    run("ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-vn", "-ac", "1", "-ar", "48000", str(voice_wav))
    score = PARTS / "score.wav"   # music bed (ducked under the voice) + sound effects
    run("uv", "run", "-q", "--with", "numpy", "--with", "scipy", "python", str(ROOT / "demo" / "score_v4.py"),
        str(OUT / "keel-promo-v4.times.json"), str(voice_wav), str(score))
    # voice + score, then one loudness for all: -16 LUFS, like the old promo
    run("ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(score), "-filter_complex",
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[v];[1:a]aformat=sample_rates=48000:channel_layouts=stereo[s];"
        "[v][s]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(final))
    print(f"video: {final} ({t:.1f} s)")


if __name__ == "__main__":
    main()
