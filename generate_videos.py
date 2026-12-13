import os
import sys
from pathlib import Path
from PIL import Image, ImageOps
import subprocess

from script_archive import archive_script

# --- Configuration ---
ILLUSTRATION_FOLDER = Path("illustrations")
MP3_FOLDER = Path("mp3")
OUTPUT_FOLDER = Path("output_videos")
# Phones are 1080 px wide or more; a 720 px video is upscaled ~1.5x on every one.
VIDEO_RESOLUTION = (1080, 1920)
# One still picture per video, so CRF 18 (visually lossless) costs little.
VIDEO_CRF = "18"

OUTPUT_FOLDER.mkdir(exist_ok=True)

def prepare_image(image_path, target_size, temp_dir=Path("temp")):
    temp_dir.mkdir(exist_ok=True)
    
    img = Image.open(image_path).convert("RGB")
    # Crop to 9:16 instead of stretching (gemini 9:16 output is 768x1344, slightly wider).
    img = ImageOps.fit(img, target_size, Image.Resampling.LANCZOS)
    temp_path = temp_dir / f"{Path(image_path).stem}_resized.png"
    img.save(temp_path)
    return temp_path

# --- Main Loop ---
illustration_files = {f.stem: f for f in ILLUSTRATION_FOLDER.iterdir() if f.is_file()}
mp3_files = {f.stem: f for f in MP3_FOLDER.iterdir() if f.is_file() and f.suffix.lower() == ".mp3"}
common_names = set(illustration_files.keys()) & set(mp3_files.keys())

# Optional targeting: `python generate_videos.py <slug> [<slug> ...]` re-renders only those
# videos (reusing existing audio + illustration). No args = all matching pairs.
def _to_stem(arg):
    name = Path(arg).name
    for suf in (".mp4", ".png", ".mp3", ".json"):
        if name.endswith(suf):
            name = name[: -len(suf)]
    return name if name.startswith("conversation_") else f"conversation_{name}"

targets = [a for a in sys.argv[1:] if not a.startswith("--")]
if targets:
    wanted = {_to_stem(a) for a in targets}
    missing = wanted - common_names
    if missing:
        print(f"❌ No matching illustration+MP3 for: {', '.join(sorted(missing))}")
        sys.exit(1)
    common_names = common_names & wanted
    print(f"🎯 Re-rendering {len(common_names)} video(s).")

if not common_names:
    print("❌ No matching illustration and MP3 files found.")
    sys.exit(1)
else:
    print(f"Found {len(common_names)} matching pairs.")

    temp_folder = Path("temp")
    temp_folder.mkdir(exist_ok=True)
    had_errors = False

    for name in sorted(common_names):
        image_path = illustration_files[name]
        audio_path = mp3_files[name]
        output_path = OUTPUT_FOLDER / f"{name}.mp4"

        try:
            print(f"Processing: {name}")

            # Prepare the image
            temp_image = prepare_image(image_path, VIDEO_RESOLUTION, temp_folder)

            # Build FFmpeg command
            cmd = [
                "ffmpeg",
                "-y",  # overwrite output
                "-loop", "1",
                "-i", str(temp_image),
                "-i", str(audio_path),
                "-c:v", "libx264",
                "-tune", "stillimage",
                "-preset", "slow",
                "-crf", VIDEO_CRF,
                "-r", "25",
                "-c:a", "aac",
                "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-shortest",
                "-movflags", "+faststart",
                str(output_path)
            ]

            subprocess.run(cmd, check=True)
            print(f"✅ Video saved: {output_path.name}")

            # Preserve the dialogue script — cleanup() wipes scripts/ on the next run.
            archived = archive_script(name)
            if archived:
                print(f"🗄️  Script archived: {archived.name} -> {archived.parent.name}/")
            else:
                print(f"⚠️  No script found to archive for {name}")

        except Exception as e:
            print(f"❌ Error processing {name}: {e}")
            had_errors = True

    # Cleanup temp images
    for f in temp_folder.glob("*"):
        f.unlink()
    temp_folder.rmdir()

    if had_errors:
        print("❌ Some videos failed to generate!")
        sys.exit(1)

    print("All videos generated!")
