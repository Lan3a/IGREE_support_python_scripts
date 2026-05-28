import cv2
import numpy as np
import os
import json

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox
    HAS_TK = True
except ImportError:
    HAS_TK = False


# =============================================================================
# Configuration / Constants
# =============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILENAME = 'vid_dashboard.config'
CONFIG_VERSION = '1.1'

# Role -> human label. Index 0 = first video selected, index 1 = second.
VIDEO_ROLES = {
    1: 'Phone EEG video',
    2: 'Face video',
}

VIDEO_FILETYPES = [
    ('Video files', '*.mp4 *.avi *.mov *.mkv *.wmv *.flv *.webm'),
    ('MP4 files',   '*.mp4'),
    ('MOV files',   '*.mov'),
    ('AVI files',   '*.avi'),
    ('MKV files',   '*.mkv'),
    ('All files',   '*.*'),
]

# Display sizes
DISPLAY_MAX_WIDTH_SINGLE = 800
DISPLAY_TARGET_HEIGHT_DUAL = 400

# Window titles
WIN_SYNC = 'Video Player (Sync Setup)'
WIN_DASH = 'Dual Video Dashboard'

# Selected videos in order: [phone_eeg, face]
VIDEOS = [None, None]


# =============================================================================
# Terminal output helpers
# =============================================================================
BAR = '=' * 72
SUB = '-' * 72


def print_banner(title):
    print(f'\n{BAR}')
    print(title.center(72))
    print(f'{BAR}')


def print_step(num, total, title):
    print(f'\n{SUB}')
    print(f'  STEP {num}/{total}: {title}')
    print(f'{SUB}')


def print_info(text):
    print(f'  [info] {text}')


def print_ok(text):
    print(f'  [ ok ] {text}')


def print_warn(text):
    print(f'  [warn] {text}')


def print_error(text):
    print(f'  [err ] {text}')


def print_action(text):
    print(f'\n  >> {text}')


def print_controls(controls):
    """controls: list[(keys, description)]"""
    print('  Controls:')
    width = max(len(k) for k, _ in controls)
    for keys, desc in controls:
        print(f'    {keys.ljust(width)}  ->  {desc}')


# =============================================================================
# Generic helpers
# =============================================================================
def time_to_seconds(time_str):
    """Convert 'HH:MM:SS' / 'MM:SS' / 'SS' to total seconds."""
    parts = list(map(int, str(time_str).split(':')))
    if len(parts) == 3:
        h, m, s = parts
        return h * 3600 + m * 60 + s
    if len(parts) == 2:
        m, s = parts
        return m * 60 + s
    return parts[0]


def seconds_to_time(total_seconds):
    """Convert seconds to 'HH:MM:SS'."""
    h = int(total_seconds // 3600)
    m = int((total_seconds % 3600) // 60)
    s = int(total_seconds % 60)
    return f'{h:02d}:{m:02d}:{s:02d}'


def resize_for_display(frame, max_width=DISPLAY_MAX_WIDTH_SINGLE):
    """Resize a frame so its width fits max_width, preserving aspect."""
    h, w = frame.shape[:2]
    if w <= max_width:
        return frame
    scale = max_width / w
    return cv2.resize(frame, (int(w * scale), int(h * scale)))


def resize_to_height(frame, target_h):
    """Resize a frame to a target height, preserving aspect."""
    h, w = frame.shape[:2]
    scale = target_h / h
    return cv2.resize(frame, (int(w * scale), int(h * scale)))


# =============================================================================
# File / config IO
# =============================================================================
def select_video_file(title):
    """Open a file dialog (or CLI prompt) to select a video file."""
    if HAS_TK:
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        path = filedialog.askopenfilename(title=title, filetypes=VIDEO_FILETYPES)
        root.destroy()
        return path
    print(title)
    path = input('  Enter the full path to the video file: ').strip().strip('"')
    return path if os.path.exists(path) else None


def ask_use_config(config_path):
    """Ask user whether to apply an existing config file."""
    if HAS_TK:
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        result = messagebox.askyesno(
            'Config File Found',
            f'A previous configuration was found:\n\n{config_path}\n\n'
            f'Apply it and jump straight to the dual-video dashboard?',
        )
        root.destroy()
        return result
    resp = input(f'  Apply existing config "{config_path}" and skip to dashboard? (y/n): ').strip().lower()
    return resp in ('y', 'yes')


def load_config(config_path):
    """Load synchronization data from config file."""
    try:
        with open(config_path, 'r') as f:
            return json.load(f)
    except Exception as e:
        print_error(f'Could not load config file: {e}')
        return None


def save_config(config_path, sync_points, start_frame, video_paths):
    """Save synchronization data to config file (with role tags)."""
    try:
        t1 = time_to_seconds(sync_points[0]['time'])
        t2 = time_to_seconds(sync_points[1]['time'])
        delay = t2 - t1
        config = {
            'version':              CONFIG_VERSION,
            'video1_role':          VIDEO_ROLES[1],
            'video2_role':          VIDEO_ROLES[2],
            'video1_path':          video_paths[0],
            'video2_path':          video_paths[1],
            'sync_points':          sync_points,
            'start_frame':          start_frame,
            'delay_seconds':        delay,
            'which_video_is_behind': 2 if delay > 0 else (1 if delay < 0 else 0),
        }
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=4)
        print_ok(f'Configuration saved -> {config_path}')
    except Exception as e:
        print_error(f'Could not save config file: {e}')


def summarize_config(config):
    """Pretty-print a loaded config so the user can verify before using it."""
    print_info(f'Config version          : {config.get("version", "unknown")}')
    print_info(f'Video 1 (Phone EEG)     : {config.get("video1_path")}')
    print_info(f'Video 2 (Face)          : {config.get("video2_path")}')
    sp = config.get('sync_points', [])
    if len(sp) >= 2:
        print_info(f'Sync point 1            : frame {sp[0].get("frame")} = {sp[0].get("time")}')
        print_info(f'Sync point 2            : frame {sp[1].get("frame")} = {sp[1].get("time")}')
    print_info(f'Start frame (video 2)   : {config.get("start_frame")}')
    delay = config.get('delay_seconds')
    if delay is not None:
        behind = config.get('which_video_is_behind', 0)
        behind_text = 'in sync' if behind == 0 else f'video {behind} is behind'
        print_info(f'Delay between videos    : {delay:.3f}s ({behind_text})')


# =============================================================================
# Video selection
# =============================================================================
def select_two_videos():
    """Prompt user to select the two videos (phone-EEG first, face second)."""
    global VIDEOS

    # ---- Select VIDEO 1: Phone EEG ------------------------------------------
    print_step(1, 3, f'Select VIDEO 1 — {VIDEO_ROLES[1]}')
    print_info('A file picker will open. Choose the Phone EEG recording.')
    print_info('Accepted: .mp4 .avi .mov .mkv .wmv .flv .webm')
    print_action('Please pick the Phone EEG video...')

    first_video = select_video_file(f'Select VIDEO 1 — {VIDEO_ROLES[1]}')
    if not first_video or not os.path.exists(first_video):
        print_error('No phone-EEG video selected (or file does not exist). Aborting.')
        return False, None
    print_ok(f'Phone EEG video: {first_video}')

    # ---- Check for existing config ------------------------------------------
    config_path = os.path.join(os.path.dirname(first_video), CONFIG_FILENAME)
    if os.path.exists(config_path):
        print_action(f'Existing config detected next to video 1: {config_path}')
        config = load_config(config_path)
        if config and 'video1_path' in config and 'video2_path' in config:
            summarize_config(config)
            if ask_use_config(config_path):
                if os.path.abspath(config['video1_path']) != os.path.abspath(first_video):
                    print_warn('Config\'s video1 path does not match the file you selected.')
                    print_warn('Discarding config and continuing manual selection.')
                else:
                    second_video = config['video2_path']
                    if os.path.exists(second_video):
                        VIDEOS = [first_video, second_video]
                        print_step(2, 3, f'Auto-load VIDEO 2 — {VIDEO_ROLES[2]}')
                        print_ok(f'Face video (from config): {second_video}')
                        print_ok('Skipping sync setup — jumping straight to the dashboard.')
                        return True, config
                    print_warn(f'Face video from config not found on disk: {second_video}')
                    print_warn('Falling back to manual selection.')
            else:
                print_info('User chose NOT to apply the config. Continuing manual selection.')

    # ---- Select VIDEO 2: Face -----------------------------------------------
    print_step(2, 3, f'Select VIDEO 2 — {VIDEO_ROLES[2]}')
    print_info('A file picker will open. Choose the Face recording.')
    print_action('Please pick the Face video...')

    second_video = select_video_file(f'Select VIDEO 2 — {VIDEO_ROLES[2]}')
    if not second_video or not os.path.exists(second_video):
        print_error('No face video selected (or file does not exist). Aborting.')
        return False, None
    print_ok(f'Face video: {second_video}')

    VIDEOS = [first_video, second_video]
    print()
    print_info('Final selection:')
    print_info(f'  VIDEO 1 ({VIDEO_ROLES[1]}): {VIDEOS[0]}')
    print_info(f'  VIDEO 2 ({VIDEO_ROLES[2]}): {VIDEOS[1]}')
    return True, None


# =============================================================================
# Single-video sync player
# =============================================================================
# (delta_seconds is None => one-frame step in given direction)
SYNC_SEEK_KEYS = {
    ord(','): ('-1 frame',  None, -1),
    ord('.'): ('+1 frame',  None, +1),
    ord('m'): ('-2s',       2.0,  -1),
    ord('/'): ('+2s',       2.0,  +1),
    ord('j'): ('-10s',      10.0, -1),
    ord('l'): ('+10s',      10.0, +1),
    ord('h'): ('-60s',      60.0, -1),
    ord(';'): ('+60s',      60.0, +1),
}


def _seek_single(cap, current_frame, total_frames, fps, delta_seconds, direction):
    """Compute new frame index for the single-video player and seek the cap."""
    if delta_seconds is None:
        new_frame = current_frame + direction
    else:
        new_frame = current_frame + direction * int(delta_seconds * fps)
    new_frame = max(0, min(total_frames - 1, new_frame))
    cap.set(cv2.CAP_PROP_POS_FRAMES, new_frame)
    return new_frame


def play_video_for_sync(video_path, video_number, role_label, require_time_input=True):
    """Play a single video and let the user pick a sync frame (and optionally enter the wall-clock time at that frame)."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print_error(f'Could not open video file: {video_path}')
        return None

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / fps if fps > 0 else 0

    print_info(f'File         : {os.path.basename(video_path)}')
    print_info(f'Role         : {role_label}')
    print_info(f'FPS          : {fps:.2f}')
    print_info(f'Total frames : {total_frames}')
    print_info(f'Duration     : {duration:.2f}s ({seconds_to_time(duration)})')

    print_controls([
        ('SPACEBAR',  'pause / resume'),
        (', / .',     'step 1 frame back / forward'),
        ('m / /',     'skip 2s back / forward'),
        ('j / l',     'skip 10s back / forward'),
        ('h / ;',     'skip 60s back / forward'),
        ('ENTER',     'set sync point at current frame'),
        ('q',         'quit (cancel)'),
    ])

    paused = False
    manually_paused = False
    current_frame = 0
    video_ended = False
    ret, frame = False, None

    while cap.isOpened():
        if not paused and not video_ended:
            ret, frame = cap.read()
            if not ret:
                video_ended = True
                print_warn('Reached end of video - staying at last frame.')
                cap.set(cv2.CAP_PROP_POS_FRAMES, total_frames - 1)
                ret, frame = cap.read()
            else:
                current_frame = int(cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1

        if not ret:
            break

        cv2.imshow(WIN_SYNC, resize_for_display(frame))
        key = cv2.waitKey(25) & 0xFF

        if key == ord('q'):
            cap.release()
            cv2.destroyAllWindows()
            print_warn('User cancelled.')
            return None

        elif key == ord(' '):
            paused = not paused
            manually_paused = paused
            print_info('Paused.' if paused else 'Resumed.')
            if not paused and current_frame < total_frames - 1:
                video_ended = False

        elif key == 13:  # ENTER
            print_ok(f'Sync point captured at frame {current_frame} (video {video_number} - {role_label}).')
            cap.release()
            cv2.destroyAllWindows()
            if not require_time_input:
                return {'video': video_number, 'role': role_label, 'frame': current_frame, 'fps': fps}
            try:
                print_action(f'Enter the wall-clock time SHOWN at frame {current_frame}.')
                print_info('Format: HH:MM:SS  (e.g. 0:02:01). Enter "0" for 00:00:00.')
                time_input = input('  Time at this frame: ').strip()
                if time_input == '0':
                    time_input = '00:00:00'
                print_ok(f'Time recorded: {time_input}')
                return {
                    'video': video_number,
                    'role':  role_label,
                    'frame': current_frame,
                    'time':  time_input,
                    'fps':   fps,
                }
            except Exception as e:
                print_error(f'Input error: {e}')
                return None

        elif key in SYNC_SEEK_KEYS:
            label, delta_s, direction = SYNC_SEEK_KEYS[key]
            current_frame = _seek_single(cap, current_frame, total_frames, fps, delta_s, direction)
            ret, frame = cap.read()
            if ret:
                cv2.imshow(WIN_SYNC, resize_for_display(frame))
            print_info(f'{label} -> frame {current_frame}')
            if video_ended and current_frame < total_frames - 1 and not manually_paused:
                video_ended = False
                paused = False

    cap.release()
    cv2.destroyAllWindows()
    return None


# =============================================================================
# Sync-point collection
# =============================================================================
def get_sync_points():
    """Collect two sync points + a start frame from the user."""
    print_banner('DUAL-VIDEO SYNCHRONIZATION SETUP')
    print('  You will set 3 things, in this order:')
    print(f'    1. A sync point on VIDEO 1 ({VIDEO_ROLES[1]}) - frame + wall-clock time.')
    print(f'    2. A sync point on VIDEO 2 ({VIDEO_ROLES[2]}) - frame + wall-clock time.')
    print(f'    3. The frame on VIDEO 2 ({VIDEO_ROLES[2]}) where you want playback to START.')
    print('  For sync points, pick any frame whose real-world time you know')
    print('  (e.g. an on-screen clock, a clap, a flash, a button-press timestamp).')

    # ---- Sync point 1 -------------------------------------------------------
    print_step(1, 3, f'Sync point on VIDEO 1 — {VIDEO_ROLES[1]}')
    print_action(f'Navigate {VIDEO_ROLES[1]} to a known-time frame, then press ENTER.')
    sp1 = play_video_for_sync(VIDEOS[0], 1, VIDEO_ROLES[1], require_time_input=True)
    if sp1 is None:
        print_error('No sync point set for VIDEO 1. Aborting.')
        return None

    # ---- Sync point 2 -------------------------------------------------------
    print_step(2, 3, f'Sync point on VIDEO 2 — {VIDEO_ROLES[2]}')
    print_action(f'Navigate {VIDEO_ROLES[2]} to a known-time frame, then press ENTER.')
    sp2 = play_video_for_sync(VIDEOS[1], 2, VIDEO_ROLES[2], require_time_input=True)
    if sp2 is None:
        print_error('No sync point set for VIDEO 2. Aborting.')
        return None

    # ---- Start frame (on video 2) ------------------------------------------
    print_step(3, 3, f'Choose playback start frame on VIDEO 2 — {VIDEO_ROLES[2]}')
    print_action(f'Navigate {VIDEO_ROLES[2]} to where you want the dashboard to BEGIN, then press ENTER.')
    sf_data = play_video_for_sync(VIDEOS[1], 3, VIDEO_ROLES[2], require_time_input=False)
    if sf_data is None:
        print_warn('No start frame chosen - defaulting to frame 0 of VIDEO 2.')
        start_frame = 0
    else:
        start_frame = sf_data['frame']
        print_ok(f'Dashboard will start at frame {start_frame} of VIDEO 2 ({VIDEO_ROLES[2]}).')

    print()
    print_info('Sync points recorded:')
    print_info(f'  VIDEO 1 ({VIDEO_ROLES[1]}): frame {sp1["frame"]} = {sp1["time"]}')
    print_info(f'  VIDEO 2 ({VIDEO_ROLES[2]}): frame {sp2["frame"]} = {sp2["time"]}')
    print_info(f'  Start frame              : {start_frame} (on VIDEO 2)')

    return [sp1, sp2], start_frame


# =============================================================================
# Timeline alignment
# =============================================================================
def calculate_alignment_params(sync_points, fps1, fps2, total_frames1, total_frames2):
    """
    For each video i:  index_i(t) = base_i + t * fps_i,  base_i = f_i - t_i * fps_i
    Returns the bases and the overall timeline range.
    """
    f1 = sync_points[0]['frame']
    t1 = time_to_seconds(sync_points[0]['time'])
    f2 = sync_points[1]['frame']
    t2 = time_to_seconds(sync_points[1]['time'])

    base1 = f1 - t1 * fps1
    base2 = f2 - t2 * fps2

    t1_min = (-base1) / fps1
    t1_max = (total_frames1 - 1 - base1) / fps1
    t2_min = (-base2) / fps2
    t2_max = (total_frames2 - 1 - base2) / fps2

    return {
        'base1': base1, 'base2': base2,
        't_start': min(t1_min, t2_min),
        't_end':   max(t1_max, t2_max),
        't1': t1, 't2': t2, 'f1': f1, 'f2': f2,
    }


def _clamped_time(new_time, base1, base2, fps1, fps2, total1, total2):
    """Clamp a target time so at least one video remains in-range."""
    idx1 = int(round(base1 + new_time * fps1))
    idx2 = int(round(base2 + new_time * fps2))
    in1 = 0 <= idx1 < total1
    in2 = 0 <= idx2 < total2
    if in1 or in2:
        return new_time
    if idx1 < 0 and idx2 < 0:
        return max((-base1) / fps1, (-base2) / fps2)
    if idx1 >= total1 and idx2 >= total2:
        return min((total1 - 1 - base1) / fps1, (total2 - 1 - base2) / fps2)
    if idx1 < 0:
        return (-base1) / fps1
    if idx2 < 0:
        return (-base2) / fps2
    if idx1 >= total1:
        return (total1 - 1 - base1) / fps1
    return (total2 - 1 - base2) / fps2


# =============================================================================
# Dual-video dashboard
# =============================================================================
# key -> (label, delta_seconds)  (frame-step uses None for delta)
DASH_SEEK_KEYS = {
    ord(','): ('-1 frame', None),
    ord('.'): ('+1 frame', None),
    ord('m'): ('-2s',      -2.0),
    ord('/'): ('+2s',      +2.0),
    ord('j'): ('-10s',     -10.0),
    ord('l'): ('+10s',     +10.0),
    ord('h'): ('-60s',     -60.0),
    ord(';'): ('+60s',     +60.0),
}


def _draw_progress_bar(img, x0, y0, width, height, fraction,
                      track_color=(60, 60, 60),
                      fill_color=(0, 220, 220),
                      border_color=(200, 200, 200)):
    """Draw a horizontal progress bar onto img with 0..1 fraction filled."""
    fraction = max(0.0, min(1.0, float(fraction)))
    cv2.rectangle(img, (x0, y0), (x0 + width, y0 + height), track_color, -1)
    fill_w = int(width * fraction)
    if fill_w > 0:
        cv2.rectangle(img, (x0, y0), (x0 + fill_w, y0 + height), fill_color, -1)
    cv2.rectangle(img, (x0, y0), (x0 + width, y0 + height), border_color, 1)


def _render_dual_frame(frame1, frame2, current_idx1, current_idx2,
                      total_frames1, total_frames2,
                      v1_out, v2_out, elapsed_ms):
    """Compose the side-by-side dashboard frame with overlays + progress bars."""
    target_h = DISPLAY_TARGET_HEIGHT_DUAL

    if frame1 is not None:
        left = resize_to_height(frame1, target_h)
    else:
        left = np.zeros((target_h, 400, 3), dtype=np.uint8)
        cv2.putText(left, 'NO FRAME', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    if frame2 is not None:
        right = resize_to_height(frame2, target_h)
    else:
        right = np.zeros((target_h, 400, 3), dtype=np.uint8)
        cv2.putText(right, 'NO FRAME', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    h1, w1 = left.shape[:2]
    h2, w2 = right.shape[:2]
    combined = np.zeros((target_h, w1 + w2, 3), dtype=np.uint8)
    combined[0:h1, 0:w1] = left
    combined[0:h2, w1:w1 + w2] = right

    # Top-left labels
    cv2.putText(combined, f'VIDEO 1 - {VIDEO_ROLES[1]}',
                (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(combined, f'  {os.path.basename(VIDEOS[0])}',
                (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
    cv2.putText(combined, f'VIDEO 2 - {VIDEO_ROLES[2]}',
                (w1 + 10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(combined, f'  {os.path.basename(VIDEOS[1])}',
                (w1 + 10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

    # Top-right frame counters
    status1 = 'ENDED' if v1_out else f'Frame: {current_idx1}'
    status2 = 'ENDED' if v2_out else f'Frame: {current_idx2}'
    color1 = (0, 0, 255) if v1_out else (255, 255, 255)
    color2 = (0, 0, 255) if v2_out else (255, 255, 255)
    cv2.putText(combined, status1, (w1 - 160, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color1, 1)
    cv2.putText(combined, status2, (w1 + w2 - 160, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color2, 1)

    # Bottom-left elapsed-time timer (on right pane)
    cv2.putText(combined, f'{elapsed_ms} ms',
                (w1 + 10, target_h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 1)

    # ---- Per-video progress bars (bottom of each pane) ---------------------
    bar_h = 6
    bar_margin_x = 6
    bar_margin_y = 4
    bar_y = target_h - bar_h - bar_margin_y

    denom1 = max(1, total_frames1 - 1)
    denom2 = max(1, total_frames2 - 1)
    frac1 = current_idx1 / denom1 if not v1_out else (1.0 if current_idx1 >= total_frames1 else 0.0)
    frac2 = current_idx2 / denom2 if not v2_out else (1.0 if current_idx2 >= total_frames2 else 0.0)

    _draw_progress_bar(
        combined,
        bar_margin_x, bar_y,
        w1 - 2 * bar_margin_x, bar_h,
        frac1,
        fill_color=(0, 0, 255) if v1_out else (0, 220, 220),
    )
    _draw_progress_bar(
        combined,
        w1 + bar_margin_x, bar_y,
        w2 - 2 * bar_margin_x, bar_h,
        frac2,
        fill_color=(0, 0, 255) if v2_out else (0, 220, 220),
    )

    # Percentage text above each bar (small)
    pct1 = f'{frac1 * 100:5.1f}%'
    pct2 = f'{frac2 * 100:5.1f}%'
    pct_y = bar_y - 4
    cv2.putText(combined, pct1,
                (bar_margin_x, pct_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
    cv2.putText(combined, pct2,
                (w1 + bar_margin_x, pct_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

    return combined


def play_videos_simultaneously(sync_points, start_frame):
    """Play both videos side-by-side, synchronized by sync_points."""
    cap1 = cv2.VideoCapture(VIDEOS[0])
    cap2 = cv2.VideoCapture(VIDEOS[1])
    if not cap1.isOpened() or not cap2.isOpened():
        print_error('Could not open one or both video files.')
        return

    fps1 = cap1.get(cv2.CAP_PROP_FPS)
    fps2 = cap2.get(cv2.CAP_PROP_FPS)
    total_frames1 = int(cap1.get(cv2.CAP_PROP_FRAME_COUNT))
    total_frames2 = int(cap2.get(cv2.CAP_PROP_FRAME_COUNT))

    print_info(f'VIDEO 1 ({VIDEO_ROLES[1]}): {fps1:.2f} FPS, {total_frames1} frames')
    print_info(f'VIDEO 2 ({VIDEO_ROLES[2]}): {fps2:.2f} FPS, {total_frames2} frames')

    align = calculate_alignment_params(sync_points, fps1, fps2, total_frames1, total_frames2)
    base1, base2 = align['base1'], align['base2']

    output_fps = max(fps1, fps2)
    time_step = 1.0 / output_fps

    # Start time is anchored to video 2's start_frame.
    start_time = (start_frame - base2) / fps2
    start_idx1 = int(round(base1 + start_time * fps1))
    start_idx2 = int(round(base2 + start_time * fps2))

    print_info(f'Anchored start time: {start_time:.3f}s')
    print_info(f'  VIDEO 1 starts at frame: {start_idx1}')
    print_info(f'  VIDEO 2 starts at frame: {start_idx2}')

    cap1.set(cv2.CAP_PROP_POS_FRAMES, max(0, start_idx1))
    cap2.set(cv2.CAP_PROP_POS_FRAMES, max(0, start_idx2))

    print()
    print_controls([
        ('SPACEBAR',  'pause / resume'),
        (', / .',     'step 1 frame back / forward'),
        ('m / /',     'skip 2s back / forward'),
        ('j / l',     'skip 10s back / forward'),
        ('h / ;',     'skip 60s back / forward'),
        ('q',         'quit dashboard'),
    ])

    paused = False
    manually_paused = False
    current_time = start_time
    last_valid_frame1 = None
    last_valid_frame2 = None
    video1_ended = False
    video2_ended = False

    while True:
        idx1 = int(round(base1 + current_time * fps1))
        idx2 = int(round(base2 + current_time * fps2))

        v1_out = idx1 < 0 or idx1 >= total_frames1
        v2_out = idx2 < 0 or idx2 >= total_frames2
        if v1_out:
            video1_ended = True
        if v2_out:
            video2_ended = True
        if video1_ended and video2_ended:
            print_info('Both videos have ended. Stopping playback.')
            break

        frame1 = None
        frame2 = None
        if not v1_out:
            cap1.set(cv2.CAP_PROP_POS_FRAMES, idx1)
            r1, f1 = cap1.read()
            if r1:
                frame1 = f1
                last_valid_frame1 = f1.copy()
        if not v2_out:
            cap2.set(cv2.CAP_PROP_POS_FRAMES, idx2)
            r2, f2 = cap2.read()
            if r2:
                frame2 = f2
                last_valid_frame2 = f2.copy()

        if frame1 is None and last_valid_frame1 is not None:
            frame1 = last_valid_frame1
        if frame2 is None and last_valid_frame2 is not None:
            frame2 = last_valid_frame2

        if frame1 is None and frame2 is None:
            print_warn('Both videos have no frames to display. Stopping playback.')
            break

        elapsed_ms = int((current_time - start_time) * 1000)
        combined = _render_dual_frame(
            frame1, frame2, idx1, idx2,
            total_frames1, total_frames2,
            v1_out, v2_out, elapsed_ms,
        )
        cv2.imshow(WIN_DASH, combined)

        if not manually_paused and not (video1_ended or video2_ended):
            current_time += time_step

        key = cv2.waitKey(25) & 0xFF
        if key == ord('q'):
            break
        elif key == ord(' '):
            paused = not paused
            manually_paused = paused
            print_info('Paused.' if paused else 'Resumed.')
        elif key in DASH_SEEK_KEYS:
            label, delta_s = DASH_SEEK_KEYS[key]
            if delta_s is None:
                # frame-by-frame: step one frame at the dashboard's time_step
                step = -time_step if key == ord(',') else +time_step
                current_time = current_time + step
            else:
                current_time = _clamped_time(
                    current_time + delta_s,
                    base1, base2, fps1, fps2, total_frames1, total_frames2,
                )
            new_idx1 = int(round(base1 + current_time * fps1))
            new_idx2 = int(round(base2 + current_time * fps2))
            print_info(f'{label} -> t={current_time:.3f}s, frames V1={new_idx1} V2={new_idx2}')
            if 0 <= new_idx1 < total_frames1:
                video1_ended = False
            if 0 <= new_idx2 < total_frames2:
                video2_ended = False

    cap1.release()
    cap2.release()
    cv2.destroyAllWindows()


# =============================================================================
# Main
# =============================================================================
def main():
    print_banner('DUAL VIDEO PLAYER WITH SYNCHRONIZATION')
    print('  Pipeline:')
    print(f'    1. Pick VIDEO 1 = {VIDEO_ROLES[1]} (phone screen recording of the EEG signal).')
    print(f'    2. Pick VIDEO 2 = {VIDEO_ROLES[2]} (camera recording of the face).')
    print('    3. (If a saved config exists next to VIDEO 1, you can apply it')
    print('        and skip straight to the dual-video dashboard.)')
    print('    4. Otherwise: mark a sync point on each video + pick a start frame.')
    print('    5. Watch both videos side-by-side, synchronized.')

    print_banner('SECTION 1 - VIDEO SELECTION')
    success, config = select_two_videos()
    if not success:
        return

    if config and 'sync_points' in config and 'start_frame' in config:
        print_banner('SECTION 2 - APPLY EXISTING CONFIG')
        print_ok('Using synchronization data from saved config.')
        sync_points = config['sync_points']
        start_frame = config['start_frame']
    else:
        print_banner('SECTION 2 - SYNCHRONIZATION SETUP')
        result = get_sync_points()
        if not result:
            print_error('Failed to collect sync points. Exiting.')
            return
        sync_points, start_frame = result
        if not sync_points or len(sync_points) < 2:
            print_error('Failed to collect sync points. Exiting.')
            return
        config_path = os.path.join(os.path.dirname(VIDEOS[0]), CONFIG_FILENAME)
        save_config(config_path, sync_points, start_frame, VIDEOS)

    print_banner('SECTION 3 - DUAL-VIDEO DASHBOARD')
    print_info('Opening side-by-side dashboard window...')
    play_videos_simultaneously(sync_points, start_frame)

    print_banner('PLAYBACK COMPLETED')


if __name__ == '__main__':
    main()
