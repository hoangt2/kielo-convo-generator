import ffmpeg
from pathlib import Path
import os
import shutil
import time
import random

# --- Configuration ---
PRESETS_DIR = Path("presets")
# The input/output directory for the video file
SOURCE_DIR = Path("output_videos") 
OUTPUT_DIR = Path("output_videos") 

# Define the name of the background music file (must be in the /presets folder)
MUSIC_FILE_NAME = "background_music.mp3"

# Define the amount to reduce the background music's volume
MUSIC_VOLUME_REDUCTION_DB = -25.0
# --- End Configuration ---

# --- Helper Functions ---

def setup_directories():
    """Ensure required directories exist."""
    PRESETS_DIR.mkdir(exist_ok=True)
    SOURCE_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)

def get_random_music_file() -> Path:
    """Randomly select a background music file from the presets folder."""
    music_files = list(PRESETS_DIR.glob("background_music*.mp3"))
    if not music_files:
        # Fallback to the default name if no glob matches
        return PRESETS_DIR / "background_music.mp3"
    return random.choice(music_files)
    
def get_video_duration(video_path: Path) -> float:
    """Get the duration of the video in seconds using ffprobe."""
    try:
        if not video_path.exists() or video_path.stat().st_size == 0:
            print(f"File does not exist or is empty: {video_path.name}")
            return 0.0

        probe = ffmpeg.probe(str(video_path))
        
        # Prioritize video stream duration
        video_stream = next((s for s in probe.get('streams', []) if s.get('codec_type') == 'video'), None)
        if video_stream and 'duration' in video_stream:
            return float(video_stream['duration'])
        
        # Fallback to format duration
        if 'duration' in probe.get('format', {}):
            return float(probe['format']['duration'])

    except ffmpeg.Error as e:
        print(f"Error probing video duration for {video_path.name}: {e.stderr.decode()}")
        return 0.0
    except Exception as e:
        print(f"An unexpected error occurred while getting duration: {e}")
        return 0.0
    
    return 0.0

# --- Core Function ---

def add_background_music(
    input_video_path: Path, 
    final_output_path: Path # This is the target path (same as input_video_path in your pipeline)
):
    """
    Adds background music to a video file, using a temporary file for mixing
    and then replaces the original video file.
    """
    setup_directories() 
    
    music_path = get_random_music_file()
    video_path = input_video_path
    
    # CRITICAL: Define a temporary output path to avoid 'same as input/output' errors in FFmpeg and shutil
    temp_output_path = final_output_path.with_name(f"temp_{final_output_path.name}")

    if not video_path.exists():
        print(f"Error: Video file not found at '{video_path}'")
        return
    
    if not music_path.exists():
        print(f"Error: Background music file not found at '{music_path}'")
        print(f"Please ensure MP3 files are in the '{PRESETS_DIR.name}' folder.")
        
        # Fallback: Allow the subtitling process to continue with the original video
        print("Skipping music mix. Allowing downstream processes to continue with original video.")
        # We explicitly skip the copy if paths are the same to avoid SameFileError
        if video_path != final_output_path:
            try:
                shutil.copy2(str(video_path), str(final_output_path))
            except shutil.SameFileError:
                pass 
        return

    print(f"Processing audio for video: {video_path.name}")
    
    try:
        # 1. Get video duration
        video_duration = get_video_duration(video_path)
        if video_duration <= 0:
            print("Error: Could not determine video duration. Skipping music addition.")
            # Fallback (same as above): ensure the original file remains for the next step
            if video_path != final_output_path:
                try:
                    shutil.copy2(str(video_path), str(final_output_path))
                except shutil.SameFileError:
                    pass
            return
        print(f"Video duration: {video_duration:.2f} seconds.")

        # 2. Define inputs
        input_video = ffmpeg.input(str(video_path))
        input_music = ffmpeg.input(str(music_path), stream_loop=-1) 

        # 3. Process video audio (original sound)
        original_audio = input_video.audio
        
        # 4. Process background music (volume and trim)
        volume_factor = 10**(MUSIC_VOLUME_REDUCTION_DB/20)
        bgm_volume_adjusted = input_music.audio.filter('volume', f'{volume_factor:.4f}')
        bgm_audio = bgm_volume_adjusted.filter('atrim', duration=video_duration)

        # 5. Mix and map
        mixed_audio = ffmpeg.filter(
            [original_audio, bgm_audio], 
            'amix', 
            inputs=2, 
            duration='first', 
            dropout_transition=0, 
            normalize=False
        )
        
        print(f"   Mixing audio (BGM reduced by {MUSIC_VOLUME_REDUCTION_DB:.1f}dB) and original video audio...")

        # 6. Output video - WRITE TO TEMPORARY FILE
        (
            ffmpeg
            .output(
                input_video.video,
                mixed_audio,
                str(temp_output_path), # <--- WRITE TO TEMP FILE
                # Copy the picture: generate_videos.py already encoded it, and a second
                # libx264 pass at default quality softened every video.
                vcodec='copy',
                acodec='aac',
                audio_bitrate='192k',
                movflags='+faststart',
                strict='experimental',
                shortest=None
            )
            .overwrite_output()
            # Set log level to 'error' to suppress most FFmpeg warnings but still show errors
            .run(quiet=True) 
        )
        
        # 7. FINAL STEP: Move the temp file to the final destination, replacing the old file
        shutil.move(str(temp_output_path), str(final_output_path))
        
        print(f"   ✅ Audio mix complete ({music_path.name}). Original file replaced by '{final_output_path.name}' with BGM.")

    except ffmpeg.Error as e:
        print("FFmpeg Error during music addition:", e.stderr.decode() if e.stderr else str(e))
        # Ensure the temp file is deleted if it failed
        if temp_output_path.exists():
            os.remove(temp_output_path)
            
        # Fallback: ensure original file is present for next step if mix failed
        if video_path != final_output_path:
            try:
                shutil.copy2(str(video_path), str(final_output_path))
            except shutil.SameFileError:
                pass

    except Exception as e:
        print("Unexpected error during music addition:", e)
        if temp_output_path.exists():
            os.remove(temp_output_path)
            
        # Fallback
        if video_path != final_output_path:
            try:
                shutil.copy2(str(video_path), str(final_output_path))
            except shutil.SameFileError:
                pass
                
    finally:
        # Final cleanup safety check
        if temp_output_path.exists():
            os.remove(temp_output_path)

def wants_background_music(video_path: Path) -> bool:
    """False when the video's idea opts out ("background_music": false in its episode)."""
    import json
    stem = video_path.stem
    slug = stem.replace("conversation_", "", 1) if stem.startswith("conversation_") else stem
    script_path = Path("scripts") / f"{slug}.json"
    try:
        idea = json.loads(script_path.read_text(encoding="utf-8")).get("idea", {})
    except Exception:
        return True
    return idea.get("background_music", True) is not False


def get_ambient_setting(video_path: Path) -> str:
    """Look up the ambient_setting for a video from its corresponding script JSON."""
    import json

    scripts_dir = Path("scripts")
    # Video name is like "conversation_slug.mp4", script is "slug.json"
    stem = video_path.stem
    # Strip "conversation_" prefix if present
    slug = stem.replace("conversation_", "", 1) if stem.startswith("conversation_") else stem
    script_path = scripts_dir / f"{slug}.json"
    
    if not script_path.exists():
        return ""  # No script found, treat as quiet
    
    try:
        with open(script_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("idea", {}).get("ambient_setting", "")
    except Exception:
        return ""


def batch_process_videos(targets=None):
    """Batch process videos in the source directory.

    Only adds background music to videos whose ambient_setting is "quiet" or unset.
    Videos with ambient sounds (e.g. café, street) skip BGM entirely.

    If `targets` (a list of slugs/filenames) is given, only those videos are processed.
    """
    setup_directories()

    video_extensions = ['*.mp4', '*.mov', '*.avi', '*.mkv']
    video_files = []
    for ext in video_extensions:
        video_files.extend(SOURCE_DIR.glob(ext))

    if targets:
        def _to_stem(arg):
            name = Path(arg).name
            for suf in ('.mp4', '.mov', '.avi', '.mkv', '.png', '.mp3', '.json'):
                if name.endswith(suf):
                    name = name[: -len(suf)]
            return name if name.startswith('conversation_') else f'conversation_{name}'
        wanted = {_to_stem(a) for a in targets}
        video_files = [v for v in video_files if v.stem in wanted]
        if not video_files:
            print(f"❌ No videos in '{SOURCE_DIR.name}' match: {', '.join(sorted(wanted))}")
            import sys
            sys.exit(1)
        print(f"🎯 Adding music to {len(video_files)} target video(s).")

    if not video_files:
        print(f"❌ No video files found in the '{SOURCE_DIR.name}' folder.")
        import sys
        sys.exit(1)

    print(f"\nFound {len(video_files)} video(s) for background music mixing.")
    
    for i, video_file_path in enumerate(video_files):
        print("\n" + "-"*40)
        print(f"Video {i+1}/{len(video_files)}: {video_file_path.name}")
        
        # Check ambient setting — only add BGM for quiet/unset ambients
        ambient = get_ambient_setting(video_file_path)
        if ambient and ambient != "quiet":
            print(f"   ⏭️  Skipping BGM — video has ambient sound [{ambient}]")
            continue
        if not wants_background_music(video_file_path):
            print("   ⏭️  Skipping BGM — the episode has background_music: false")
            continue
        
        # Process in-place (the function handles the temp file)
        add_background_music(
            input_video_path=video_file_path, 
            final_output_path=video_file_path
        )

if __name__ == "__main__":
    import sys
    targets = [a for a in sys.argv[1:] if not a.startswith("--")]
    batch_process_videos(targets=targets or None)