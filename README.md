# Astra FX

An offline motion graph editor and a single-shot video renderer. A human, Codex and Claude Code can all edit the same JSON project. No After Effects install, paid plugin or model API is needed.

## Try the graph

Clone the private repository with an authorized GitHub account or download and extract its ZIP. Open **editor/index.html** locally in a modern desktop browser. Keep the editor folder together. The editor has a built-in three-second example that matches [push.json](push.json).

1. Press Space to play. Load a local video to replace the test graphic. It stays on the device.
2. Select Zoom, then select the diamond at frame 45. Drag either circular handle to reshape the release after the impact. The handle's horizontal position changes timing and its height changes the value.
3. Choose Velocity to inspect the signed rate of change. At frame 22 zoom should already be moving. At frame 45 the push reverses.
4. Click the grid or use the arrow keys to scrub. Use **+ Key** to insert a key. Drag a diamond or use the number fields. The first and last keys are pinned in time.
5. Undo with Ctrl/Cmd Z and redo with Ctrl/Cmd Shift Z. Export JSON to keep the revision. Save before closing. Open JSON accepts 0.2 projects.

The live view is a muted framing guide. It approximates glow with brightness and omits motion blur and mirrored borders. Use the Python preview to judge final effects. Browser video seeking depends on codec support. The editor does not upload or bundle your video.

## Run from a terminal

Use Python 3.10+ with NumPy and Pillow, plus FFmpeg and ffprobe on PATH. Use an FFmpeg build with libx264 and AAC. From a clone, activate a Python virtual environment, then run

```sh
python -m pip install -r requirements.txt
python astra.py validate push.json
python astra.py sample push.json --frame 22
python astra.py sample push.json --frame 48.5
```

For a render, supply a local video at least three seconds long and two unused MP4 paths on a filesystem that supports hard links. The preview scales to a maximum long side of 640 pixels. Final output uses project dimensions.

```sh
python astra.py preview push.json clip.mp4 preview-v1.mp4
python astra.py render push.json clip.mp4 final-v1.mp4
```

No clip handy? Create a silent test pattern with FFmpeg.

```sh
ffmpeg -n -f lavfi -i testsrc2=size=640x360:rate=30:duration=3 -c:v libx264 clip.mp4
```

Commands emit newline-delimited JSON on stdout. Progress includes completed and total frame counts. Errors return a nonzero exit status. The sample command reports channel values and signed velocity per second. To migrate an older edit without changing its easing, run

```sh
python astra.py upgrade impact.json migrated.json
```

## Codex and Claude Code

Both need access to this private repo, the source clip and an environment with the rendering dependencies. A local clone opened by both tools is sufficient. For separate environments, share the same source media privately and transfer the project JSON or commit it on a project branch. No account linking, remote execution or live collaboration service is included.

Try this instruction in either coding agent

> Read AGENTS.md. Copy push.json to local/take-02.json, creating the directory if needed. Keep the peak at frame 45, reduce the shake peak by half and preserve zoom. Compare samples at 22, 45 and 52, validate, then render a preview with my supplied clip. Report the JSON and MP4 paths and any missing inputs.

## Project format 0.2

See [push.json](push.json) for a complete example. In a new project change dimensions and timing in JSON. Use 720 × 1280 for a vertical test. Changing the duration requires updating every track's last key.

| Setting | Allowed values |
| --- | --- |
| version | String `0.2` |
| frames, fps | 2–36000 frames at 1–120 integer fps. Time starts at zero. |
| width, height | Even integers 64–3840 |
| threshold | Glow cutoff from 0 to 0.99 in approximate linear light |
| shutter, samples | 0–360 degrees and 1–16 camera samples. Zero shutter or one sample disables camera blur. |
| tracks | Exactly zoom, x, y, roll, shake and glow. Each track has its own key times. |
| zoom, roll | Scale 1–3 and clockwise rotation −25 to 25 degrees |
| x, y | Fraction of image width or height from −0.25 to 0.25. Positive moves the image right or down. |
| shake, glow | Shake 0–0.05 of the shorter dimension and bloom gain 0–3 |

Every key has an increasing integer frame `f`, numeric value `v` and outgoing `mode`. Each track starts at 0 and ends at frames minus one. Use auto on the final key. The allowed modes are

- **auto** computes monotone cubic tangents. Consecutive auto segments carry velocity through moving keys and stop at extrema.
- **ease** brings the curve to rest at both ends of that segment.
- **linear** maintains a constant rate.
- **hold** keeps the value until the next key. The instantaneous jump has no finite velocity.
- **bezier** adds `cp: [x1, y1, x2, y2]`. The two X coordinates are fractions of segment duration with 0.01 ≤ x1 ≤ x2 ≤ 0.99. Both Y coordinates are absolute channel values within range. Example for zoom from 1.34 toward 1.13

```json
{"f":45,"v":1.34,"mode":"bezier","cp":[0.18,1.34,0.36,1.13]}
```

At a key the reported slope belongs to the next segment. Beyond the last frame velocity is zero. Changing modes can introduce a speed jump. Inserting a key into a custom or eased segment replaces that segment with auto interpolation. Undo restores the original handles.

## Scope and tests

This version renders one continuous shot from the start, center cropped to fill the output, with the first audio track re-encoded if available. It runs on CPU. Motion blur samples the virtual camera only. There is no object optical flow, source time remapping, multi-shot timeline, Blender integration or hosted preview yet. Use local, trusted media. Keep source clips, credentials and renders out of Git.

Run `python -m unittest -v` for motion, migration, validation and FFmpeg tests. With Node 18+ installed the suite also compares browser and Python curve calculations. Run `node test_editor.js` to exercise the editor handlers with a minimal simulated document. Check the layout, playback and download in a real browser before a release.

Next priorities are retaining the exact curve when inserting a key, linked handles, per-shot cuts and a shared audio clock.
