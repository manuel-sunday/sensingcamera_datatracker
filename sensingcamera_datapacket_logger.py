import re
import time
import math
from pywinauto import Application, findwindows

def format_elapsed(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def find_sensing_app():
    try:
        app = Application(backend="uia").connect(path="sensingCaptureV3.exe")
        return app
    except Exception:
        pass
    try:
        handles = findwindows.find_windows(title_re=".*SensingCapture.*")
        if handles:
            return Application(backend="uia").connect(handle=handles[0])
    except Exception:
        pass
    return None

def find_camera_element(app):
    """Find and cache the UI element containing frame count, fps."""
    try:
        win = app.top_window()
        for ctrl_type in ("Group", "Image"):
            for elem in win.descendants(control_type=ctrl_type):
                if "frame count" in elem.window_text().lower():
                    return elem
    except Exception:
        pass
    return None

def parse_camera_text(text):
    """Extract camera name, time, frame_count and fps from SENSING status string."""
    name_match  = re.match(r'(\w+)', text)
    time_match  = re.search(r'time:\s*([\d\-:]+)', text, re.IGNORECASE)
    frame_match = re.search(r'frame count[^\d]*(\d+)', text, re.IGNORECASE)
    fps_match   = re.search(r'fps[^\d]*(\d+)', text, re.IGNORECASE)
    name        = name_match.group(1)        if name_match  else "unknown"
    cam_time    = time_match.group(1)        if time_match  else "--"
    frame_count = int(frame_match.group(1))  if frame_match else None
    fps         = int(fps_match.group(1))    if fps_match   else None
    return name, cam_time, frame_count, fps

def monitor(frames_per_poll=10):

    app = find_sensing_app()
    if not app:
        print("\nERROR: SensingCaptureV3 window not found. Is the software running?\n")
        return

    # Cache the UI element once at startup
    camera_elem = find_camera_element(app)
    if camera_elem is None:
        print("\nERROR: Could not find camera status element in SENSING window.\n")
        return

    # Read initial values directly from SENSING UI
    text = camera_elem.window_text()
    cam_name, cam_time, start_frame_count, detected_fps = parse_camera_text(text)
    if start_frame_count is None:
        print("\nERROR: Could not parse frame count from SENSING window.\n")
        return

    expected_fps   = detected_fps if detected_fps else 30
    poll_interval  = frames_per_poll / expected_fps
    expected_delta = frames_per_poll  # always a whole number

    print()
    print("=" * 62)
    print("   SENSING PANDA  —  Packet Loss Monitor")
    print("=" * 62)
    print(f"   Camera        : {cam_name}")
    print(f"   FPS           : {expected_fps}")
    print(f"   Session time  : {cam_time}")
    print(f"   Frame count   : {start_frame_count}")
    print(f"   Frames/poll   : {frames_per_poll}  ({poll_interval*1000:.1f} ms)")
    print("=" * 62)
    print("   Press Ctrl+C to stop")
    print("=" * 62)
    print()
    print(f"   {'CamTime':>10}  {'FrameCount':>11}  {'Delta':>7}  {'Dropped':>8}  {'FPS':>6}  {'Jitter(±ms)':>12}  {'Status':>10}")
    print(f"   {'-'*10}  {'-'*11}  {'-'*7}  {'-'*8}  {'-'*6}  {'-'*12}  {'-'*10}")

    last_frame_count = start_frame_count
    total_dropped = 0
    start_time = time.time()
    last_time = start_time

    # Welford's for running jitter
    jitter_n    = 0
    jitter_mean = 0.0
    jitter_M2   = 0.0
    jitter_ms   = 0.0

    try:
        while True:
            time.sleep(poll_interval)
            current_time = time.time()
            elapsed  = current_time - start_time
            interval = current_time - last_time

            try:
                text = camera_elem.window_text()
            except Exception:
                # Element went stale — try to re-find it
                camera_elem = find_camera_element(app)
                if camera_elem is None:
                    print(f"\n   *** Window lost at {format_elapsed(elapsed)} ***\n")
                    last_time = current_time
                    continue
                text = camera_elem.window_text()

            _, cam_time, frame_count, _ = parse_camera_text(text)
            if frame_count is None:
                last_time = current_time
                continue

            delta      = frame_count - last_frame_count
            actual_fps = delta / interval

            # Update running jitter (std dev of inter-poll frame deltas)
            jitter_n += 1
            d = delta - jitter_mean
            jitter_mean += d / jitter_n
            jitter_M2   += d * (delta - jitter_mean)
            jitter_frames = math.sqrt(jitter_M2 / jitter_n) if jitter_n > 1 else 0.0
            jitter_ms     = (jitter_frames / expected_fps) * 1000

            dropped = max(0, round(expected_delta - delta))
            if dropped > 0:
                total_dropped += dropped
                print(f"\n   *** DROP at {format_elapsed(elapsed)} — "
                      f"expected ~{expected_delta:.0f} frames, got {delta} "
                      f"({dropped} dropped) | running total: {total_dropped} ***\n")

            status = "OK" if dropped == 0 else "LOSS"
            print(f"   {cam_time:>10}  {frame_count:>11}  {delta:>7}  {total_dropped:>8}  "
                  f"{actual_fps:>6.1f}  {jitter_ms:>12.2f}  {status:>10}")

            last_frame_count = frame_count
            last_time = current_time

    except KeyboardInterrupt:
        print()

    finally:
        elapsed = time.time() - start_time
        total_frames = last_frame_count - start_frame_count
        avg_fps = total_frames / elapsed if elapsed > 0 else 0
        print()
        print("=" * 62)
        print("   FINAL SUMMARY")
        print("=" * 62)
        print(f"   Duration        : {format_elapsed(elapsed)}")
        print(f"   Camera FPS      : {expected_fps}")
        print(f"   Frames/poll     : {frames_per_poll}  ({poll_interval*1000:.1f} ms)")
        print(f"   Frames received : {total_frames}")
        print(f"   Frames dropped  : {total_dropped}")
        print(f"   Average FPS     : {avg_fps:.1f}")
        print(f"   Jitter (std dev): {jitter_ms:.2f} ms")
        print("=" * 62)
        print()

if __name__ == "__main__":
    monitor(frames_per_poll=10)
