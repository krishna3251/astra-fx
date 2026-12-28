# Astra FX 0.3

An offline motion graph editor and a single-shot video renderer. A human, Codex and Claude Code can all edit the same JSON project. No After Effects install, paid plugin or model API is needed.

## Try the graph

Clone the private repository with an authorized GitHub account or download and extract its ZIP. Open **editor/index.html** locally in a modern desktop browser. Keep the editor folder together. The editor has a built-in six-second example that matches [ramp.json](ramp.json).

1. Press Space to play. Load a local video to replace the test graphic. It stays on the device.
2. Select Zoom at frame 20. The blue incoming and white outgoing controls share a tangent. Drag either one to keep the movement smooth across the key. Unlink to change one side independently.
3. Choose Velocity to inspect the signed rate of change. At frame 20 the zoom rate is +0.06 per second. The camera reverses at frame 45.
4. Click the grid or use the arrow keys to scrub. Use **+ Key** to insert a key. Drag a diamond or use the number fields. The first and last keys are pinned in time.
5. Undo with Ctrl/Cmd Z and redo with Ctrl/Cmd Shift Z. Export JSON to keep the revision. Save before closing. Open JSON accepts 0.2 and 0.3 projects. Older files open at 1× and export as 0.3.

The live view is a muted framing guide. It approximates glow with brightness and omits motion blur and mirrored borders. Use the Python preview to judge final effects. Browser video seeking depends on codec support. The editor does not upload or bundle your video.

## Speed ramps and easing

Select **Playback speed → Value** to edit the rate directly. The horizontal axis is output time. Values are multiples of normal speed. The Velocity view on this track shows how fast the playback rate changes. The source readout shows the corresponding position in the clip.

- **Slow → fast** dips to 0.4× then climbs to 1.6×. **Fast → slow** reverses the order. Both end on the same source time as normal playback.
- **Freeze & release** holds a frame through the middle of the shot. It ends earlier in the source footage. Choose **Normal** to reset. These options replace only the speed track and support undo.
- To line up a hit with the original audio, balance extra and missing speed around 1× before the beat. Inspect `source_seconds` with the sample command. The demo rejoins the original at output frames 60, 120 and 178.
- For a continuous join between two curves, select their shared key and use **Link handles**. This converts both segments to cubic Béziers and copies the outgoing slope to the incoming side. The handle lengths stay independent. Changing one segment to a non-Bézier mode releases its links. Holds and endpoints cannot be linked.

The outgoing curve menu includes these presets. Each one scales to the distance between the keys. The labels describe the shape of the easing curve.

| Menu | JSON mode | Use |
| --- | --- | --- |
| Soft glide | `sine` | Gentle starts and stops |
| Accelerate | `accelerate` | Build speed toward a cut |
| Decelerate | `decelerate` | Settle after movement |
| Steep S | `expo` | Stronger mid-segment motion |
| Snap out | `snap` | Fast release and long tail |
| Late push | `anticipate` | Delay most movement until the end |

## Run from a terminal

Use Python 3.10+ with NumPy and Pillow, plus FFmpeg and ffprobe on PATH. Use an FFmpeg build with libx264 and AAC. From a clone, activate a Python virtual environment, then run

```sh
python -m pip install -r requirements.txt
python astra.py validate ramp.json
python astra.py sample ramp.json --frame 20
python astra.py sample ramp.json --frame 48.5
```

For a render, supply a local video at least six seconds long for the demo and two unused MP4 paths on a filesystem that supports hard links. The preview scales to a maximum long side of 640 pixels. Final output uses project dimensions.

```sh
python astra.py preview ramp.json clip.mp4 preview-v1.mp4
python astra.py render ramp.json clip.mp4 final-v1.mp4
```

No clip handy? Create a silent test pattern with FFmpeg.

```sh
ffmpeg -n -f lavfi -i testsrc2=size=640x360:rate=30:duration=6 -c:v libx264 clip.mp4
```

Commands emit newline-delimited JSON on stdout. Progress includes completed and total frame counts. Errors return a nonzero exit status. The sample command reports source time, channel values and signed velocity per second. The renderer emits a mapping event with the source rate and repeated-frame count. To migrate an older edit without changing its easing, run

```sh
python astra.py upgrade impact.json migrated.json
```

## Codex and Claude Code

Both need access to this private repo, the source clip and an environment with the rendering dependencies. A local clone opened by both tools is sufficient. For separate environments, share the same source media privately and transfer the project JSON or commit it on a project branch. No account linking, remote execution or live collaboration service is included.

Try this instruction in either coding agent

> Read AGENTS.md. Copy ramp.json to local/take-02.json, creating the directory if needed. Keep the peak at frame 45, reduce the shake peak by half and preserve zoom. Compare samples at 20, 45 and 52, validate, then render a preview with my supplied clip. Report the JSON and MP4 paths and any missing inputs.

## Project format 0.3

See [ramp.json](ramp.json) for a complete example. In a new project change dimensions and timing in JSON. Use 720 × 1280 for a vertical test. Changing the duration requires updating every track's last key.

| Setting | Allowed values |
| --- | --- |
| version | String `0.3` |
| frames, fps | 2–36000 frames at 1–120 integer fps. Time starts at zero. |
| width, height | Even integers 64–3840 |
| threshold | Glow cutoff from 0 to 0.99 in approximate linear light |
| shutter, samples | 0–360 degrees and 1–16 camera samples. Zero shutter or one sample disables camera blur. |
| tracks | Exactly zoom, x, y, roll, shake, glow and speed. Each track has its own key times. |
| zoom, roll | Scale 1–3 and clockwise rotation −25 to 25 degrees |
| x, y | Fraction of image width or height from −0.25 to 0.25. Positive moves the image right or down. |
| shake, glow | Shake 0–0.05 of the shorter dimension and bloom gain 0–3 |
| speed | 0–8× forward playback. 0 means freeze. |

Every key has an increasing integer frame `f`, numeric value `v` and outgoing `mode`. Each track starts at 0 and ends at frames minus one. Use auto on the final key. Alongside the six presets, the available modes are

- **auto** computes monotone cubic tangents. Consecutive auto segments carry velocity through moving keys and stop at extrema.
- **ease** brings the curve to rest at both ends of that segment.
- **linear** maintains a constant rate.
- **hold** keeps the value until the next key. The instantaneous jump has no finite velocity.
- **bezier** adds `cp: [x1, y1, x2, y2]`. The two X coordinates are fractions of segment duration with 0.01 ≤ x1 ≤ x2 ≤ 0.99. Both Y coordinates are absolute channel values within range. Example for zoom from 1.34 toward 1.13

```json
{"f":45,"v":1.34,"mode":"bezier","cp":[0.18,1.34,0.36,1.13]}
```

At a key the reported slope belongs to the next segment. Beyond the last frame velocity is zero. Changing modes can introduce a speed jump. Inserting a key splits the curve without changing its path. Nearby auto segments may convert to Béziers to preserve timing. A split that cannot satisfy the handle limits is rejected.

A shared interior key may set `"linked": true` when both adjacent segments are Béziers and their slopes match in units per output frame. For a scripted change use this helper. The index is zero based.

```python
import json
from motion import link_key, load, upgrade

project = upgrade(load("ramp.json"))
link_key(project, "zoom", 1, slope=0.002)
with open("take-linked.json", "x") as dest:
    json.dump(project, dest, indent=2)
```

### Time mapping and audio

Source time is the integral of speed over output time. The engine evaluates the cubic timing handles and integrates each segment in parameter space. The time map is independent of the camera tracks. A constant 0.5× speed advances one source second in two output seconds. A constant 2× speed requires approximately twice the source duration. A short source fails without publishing a partial MP4.

The first audio stream remains at original speed from time zero, trimmed to the output duration if long enough. This is useful for a music edit. Dialogue and embedded action sounds may go out of sync. The renderer decodes variable-rate footage onto a constant-rate grid. It chooses the nearest available sample for a speed ramp and can reuse or skip frames. A 60 fps source at 0.5× can supply every frame of a 30 fps output. A 30 fps source at 0.5× will repeat frames. No optical-flow frames are generated. The browser uses playback-rate changes and seeks for an approximate muted preview. Use the Python render for frame checks.

## Scope and tests

This version renders one continuous shot from the start, center cropped to fill the output, with the first audio track re-encoded if available. It runs on CPU. Motion blur samples the virtual camera only. There is no reverse playback, multi-shot timeline, Blender integration or hosted preview yet. Use local, trusted media. Keep source clips, credentials and renders out of Git.

Run `python -m unittest -v` for motion, migration, validation and FFmpeg tests. With Node 18+ installed the suite also compares browser and Python curve calculations. Run `node test_editor.js` to exercise the editor handlers with a minimal simulated document. Check the layout, playback and download in a real browser before a release.

Legacy fixtures remain available in push.json (0.2) and impact.json (0.1). The CLI accepts both formats. Run upgrade to make an editable 0.3 copy.
