"""1) Extract poster (settled hook frame @1.5s) -> ../brag.jpg
2) Bake it in as frame 0 of ../brag.mp4 (replace, don't add: duration/sync unchanged)."""
import subprocess
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-2000:])
        raise SystemExit(r.returncode)

run([FF, "-y", "-ss", "1.5", "-i", "../brag.mp4", "-frames:v", "1", "-q:v", "2", "../brag.jpg"])
print("poster extracted")

run([
    FF, "-y",
    "-loop", "1", "-framerate", "30", "-i", "../brag.jpg",
    "-i", "../brag.mp4",
    "-filter_complex",
    "[0:v]trim=end_frame=1,setpts=PTS-STARTPTS,format=yuv420p[p];"
    "[1:v]trim=start_frame=1,setpts=PTS-STARTPTS[v];"
    "[p][v]concat=n=2:v=1:a=0[outv]",
    "-map", "[outv]", "-map", "1:a",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
    "-c:a", "copy", "-movflags", "+faststart",
    "brag-final.mp4",
])
print("frame0 baked")

run([FF, "-y", "-i", "brag-final.mp4", "-c", "copy", "../brag.mp4"])
print("replaced ../brag.mp4")

r = subprocess.run([FF, "-i", "../brag.mp4"], capture_output=True, text=True)
for line in r.stderr.splitlines():
    if "Duration" in line or "Stream" in line:
        print(line.strip())
