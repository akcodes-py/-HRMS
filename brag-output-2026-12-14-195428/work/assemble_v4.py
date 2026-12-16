"""Assemble the v4 brag video: 9 static stills -> fade-through-black transitions -> music."""

import subprocess

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
DURS = [3.0, 3.4, 3.4, 3.4, 3.4, 3.4, 3.4, 3.4, 3.2]
XF = 0.6
FINAL = sum(DURS) - (len(DURS) - 1) * XF

cmd = [FF, "-y"]
for index, duration in enumerate(DURS, start=1):
    cmd += ["-loop", "1", "-framerate", "30", "-t", str(duration), "-i", f"s{index}.png"]
cmd += ["-i", "music.wav"]

filters = []
for index in range(len(DURS)):
    filters.append(f"[{index}:v]scale=1920:1080,fps=30,format=yuv420p,setsar=1[v{index}]")

offset = DURS[0] - XF
previous = "v0"
for index in range(1, len(DURS)):
    out = f"x{index}"
    filters.append(
        f"[{previous}][v{index}]xfade=transition=fadeblack:duration={XF}:offset={offset:.2f}[{out}]"
    )
    offset += DURS[index] - XF
    previous = out

audio_index = len(DURS)
filters.append(
    f"[{audio_index}:a]atrim=0:{FINAL:.2f},asetpts=PTS-STARTPTS,"
    f"afade=t=in:st=0:d=0.4,afade=t=out:st={FINAL - 0.8:.2f}:d=0.8[aout]"
)

cmd += [
    "-filter_complex", ";".join(filters),
    "-map", f"[{previous}]", "-map", "[aout]",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
    "../brag.mp4",
]
print(f"running ffmpeg (final ~{FINAL:.1f}s)...")
result = subprocess.run(cmd, capture_output=True, text=True)
print(result.stderr[-2500:] if result.returncode else "OK")
raise SystemExit(result.returncode)
