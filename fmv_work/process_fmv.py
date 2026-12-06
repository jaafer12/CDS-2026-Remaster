"""Upscale CDS2 Bink videos 2x with Real-ESRGAN, burn Arabic subtitles, re-encode to Bink 1.

Usage: python process_fmv.py [NAME ...]      (no names = all videos)
Outputs go to fmv_work\\out\\<NAME>.bik ; the game folder is not touched.
"""
import json, os, shutil, subprocess, sys

W = os.path.dirname(os.path.abspath(__file__))
FMV = os.path.join(os.path.dirname(W), "Conflict.Desert.Storm.the two part.(1+2).pc",
                   "Conflict Desert Storm II Back to Baghdad", "Data", "FMV")
ESRGAN = os.path.join(W, "tools", "esrgan")
RAD = r"C:\Program Files (x86)\RADVideo\radvideo64.exe"
CUES = json.load(open(os.path.join(W, "cues_ar.json"), encoding="utf-8"))
OUT = os.path.join(W, "out")


def cue_key(name):
    """UK videos share the US subtitles."""
    for k in CUES:
        if k.lower() == name.lower():
            return k
        if name.lower().replace("uk", "us") == k.lower():
            return k
    return None


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,nb_frames", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    n, d = s["r_frame_rate"].split("/")
    return s["width"], s["height"], float(n) / float(d)


def ass_time(t):
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def write_ass(path, cues, w, h):
    size = round(h * 0.052)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: AR,Tahoma,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,1,0,0,0,100,100,0,0,1,"
        f"{max(2, size // 14)},1,2,{w // 12},{w // 12},{round(h * 0.05)},178",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, end, text in cues:
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},AR,,0,0,0,,\u202b{text}\u202c")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")


def ff_path(p):
    """Escape a Windows path for an ffmpeg filter argument."""
    return p.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def process(name):
    src = os.path.join(FMV, name + ".bik")
    dst = os.path.join(OUT, name + ".bik")
    if os.path.exists(dst):
        print(name, "already done")
        return
    w, h, fps = probe(src)
    tmp = os.path.join(W, "tmp", name)
    frames, up = os.path.join(tmp, "frames"), os.path.join(tmp, "up")
    os.makedirs(frames, exist_ok=True)
    os.makedirs(up, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    mp4 = os.path.join(W, "masters", name + ".mp4")
    os.makedirs(os.path.dirname(mp4), exist_ok=True)
    if not os.path.exists(mp4):
        make_master(src, w, h, fps, tmp, frames, up, mp4, name)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_packets", "-of", "csv=p=0", src],
                           capture_output=True, text=True, check=True).stdout)
    # Bink 1, same frame rate; 2x the original data rate for 4x the pixels.
    rate = int(os.path.getsize(src) / (n / fps) * 2)
    subprocess.run([RAD, "Bink", mp4, dst, "/Bink1Old", "/O", f"/DataRate{rate}", "/#"], check=True)
    if not os.path.exists(dst):
        raise RuntimeError("Bink encode failed: " + name)
    print(name, f"{w * 2}x{h * 2}", f"{os.path.getsize(dst) / 1e6:.1f} MB", "subs" if cue_key(name) else "", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


def make_master(src, w, h, fps, tmp, frames, up, mp4, name):
    if not os.listdir(frames):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, os.path.join(frames, "%05d.png")], check=True)
    n = len(os.listdir(frames))
    if len(os.listdir(up)) < n:
        subprocess.run([os.path.join(ESRGAN, "realesrgan-ncnn-vulkan.exe"), "-i", frames, "-o", up,
                        "-n", "realesr-animevideov3", "-s", "2", "-m", os.path.join(ESRGAN, "models"), "-f", "png"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    W2, H2 = w * 2, h * 2

    vf = "format=yuv420p"
    key = cue_key(name)
    if key:
        ass = os.path.join(tmp, "subs.ass")
        write_ass(ass, CUES[key], W2, H2)
        vf = f"subtitles='{ff_path(ass)}',format=yuv420p"
    part = mp4 + ".part.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", f"{fps:g}", "-i", os.path.join(up, "%05d.png"),
                    "-i", src, "-map", "0:v", "-map", "1:a?", "-vf", vf,
                    "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-c:a", "aac", "-b:a", "256k",
                    part], check=True)
    os.replace(part, mp4)


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(os.path.splitext(f)[0] for f in os.listdir(FMV) if f.lower().endswith(".bik"))
    for nm in names:
        process(nm)
