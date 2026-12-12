"""Music and sound effects for promo v4, built from the old promo's own tools (~/Downloads/promo):
its SFX palette (its ambient pad is off: MUSIC_GAIN = 0).

    uv run -q --with numpy --with scipy python demo/score_v4.py <times.json> <voice.wav> <score.wav>
Called by demo/build_v4.py. Writes a stereo 48 kHz wav without the voice.
"""
import json
import sys
import wave
from pathlib import Path

import numpy as np

PROMO = Path.home() / "Downloads" / "promo"
sys.path[:0] = [str(PROMO), str(PROMO / "tools")]
import sfx_palette as S  # noqa: E402
from score import vo_envelope, warm_ambient_bed  # noqa: E402

SR = 48000
HOOK = {"cards": [0.5, 3.2, 5.77, 8.25], "drop": 11.86, "land1": 12.31, "land2": 12.81}  # design/hook/hook.html
MUSIC_GAIN = 0.0    # Karim, 12 Dec: no background music
MUSIC_FROM = 16.9   # end of the hook (HOOK_CUT in build_v4.py)
QUIET = 0.45        # sound effects after the hook, kept soft; the hook's PRN drop stays as is
SFX_GAIN = 0.6


def sfx_events(parts):
    """(time, kind, amp): the hook's beats, the old promo's events where its footage is used, a whoosh at each cut."""
    ev = [(t, "pop", 0.7) for t in HOOK["cards"]]
    ev += [(HOOK["drop"] - 0.05, "fall", 0.9), (HOOK["land1"], "thud", 1.0), (HOOK["land2"], "thud", 0.6),
           (HOOK["land2"] + 0.05, "chime", 0.7)]
    old = json.loads((PROMO / "events.json").read_text())["events"]
    for p in parts[1:]:
        start, speed, at = p["start"], p["speed"], 0.0
        name = p["part"]
        if p["pieces"][0][0] == "old" and p["pieces"][0][1] == 0.0:   # into the promo
            ev.append((start, "whoosh", 0.5))
        for src, a, b in p["pieces"]:
            if src == "old":
                ev += [(start + at + (e["t"] - a) / speed, e["kind"], e.get("amp", 0.6)) for e in old if a <= e["t"] < b]
            elif at == 0:
                ev.append((start, "whoosh", 0.45))   # into a screen clip
            at += (b - a) / speed
    keel = next(p for p in parts if p["pieces"][0][1] == 44.25)["start"]   # "Meet Keel" card
    end = parts[-1]["start"]
    ev += [(keel + 0.2, "chime", 0.8), (end + 0.2, "sub", 0.6), (end + 0.25, "chime", 0.9)]
    return ev


def place(sc, t, kind, amp):
    if kind == "whoosh":
        sc.place(S.air(0.55, 220, 1800, 1.3, 0.42), t=max(0, t - 0.12), gain=0.22 * amp, send=0.45)
    elif kind == "tick":
        sc.place(S.wood(210, 0.09), t=t, gain=0.18 * amp, send=0.25)
    elif kind == "click":
        sc.place(S.wood(280, 0.08), t=t, gain=0.20 * amp, send=0.20)
    elif kind == "confirm":
        sc.place(S.wood(240, 0.10), t=t, gain=0.24 * amp, send=0.25)
        sc.place(S.glass(587.33, 0.65, 0.6), t=t + 0.03, gain=0.12 * amp, send=0.45)
    elif kind == "sub":
        sc.place(S.sub(58, 0.75), t=t, gain=0.38 * amp, send=0.30)
    elif kind == "chime":
        sc.place(S.glass(440.0, 1.1, 0.55), t=t, gain=0.12 * amp, pan=-0.15, send=0.50)
        sc.place(S.glass(659.25, 1.1, 0.55), t=t + 0.05, gain=0.10 * amp, pan=0.15, send=0.50)
    elif kind == "pop":
        sc.place(S.bubble(520, 0.22), t=t, gain=0.35 * amp, send=0.25)
    elif kind == "fall":
        sc.place(S.air(0.5, 2600, 300, 1.2, 0.5), t=t, gain=0.30 * amp, send=0.35)
    elif kind == "thud":
        sc.place(S.sub(52, 0.6), t=t, gain=0.55 * amp, send=0.25)
        sc.place(S.wood(120, 0.12), t=t, gain=0.30 * amp, send=0.20)


def main(times_json, voice_wav, out_wav):
    info = json.loads(Path(times_json).read_text())
    dur, parts = info["dur"], info["parts"]
    n = int(round(dur * SR))
    with wave.open(voice_wav, "rb") as w:
        vo = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    vo = np.pad(vo, (0, max(0, n - len(vo))))[:n]

    sc = S.Score(dur=dur)
    for t, kind, amp in sfx_events(parts):
        place(sc, t, kind, amp if t < MUSIC_FROM else amp * QUIET)
    sfx = sc.mix(peak_db=-8.0)
    sfx = np.pad(sfx, ((0, max(0, n - len(sfx))), (0, 0)))[:n]

    i0 = int(MUSIC_FROM * SR)
    bed = np.zeros((n, 2))
    if MUSIC_GAIN:
        bed[i0:] = warm_ambient_bed((n - i0) / SR)[: n - i0]
    duck = 1.0 - 0.80 * np.clip(vo_envelope(vo) / 0.08, 0.0, 1.0)   # ~14 dB under speech
    mix = bed * duck[:, None] * MUSIC_GAIN + sfx * SFX_GAIN
    pcm = np.clip(np.rint(mix * 32767), -32768, 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    print(f"score: {out_wav} ({dur:.1f} s, {len(sc.events)} sound effects)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
