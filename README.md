# Astra FX · 1.0

**New chat or coding session?** [Start here](START-HERE.md) on the [v1.0 development branch](https://github.com/krishna3251/astra-fx/tree/dev/v10-engine-0b152dd). Read all tracked Markdown before acting on a task. Use `python context.py` to print the documents, including subfolders. The [project plan](Astra-FX-Plan.md) records progress and the [agent instructions](AGENTS.md) cover optional choices. Use only generated media for development.

An offline motion graph editor, single-shot video renderer and separate timeline compositor. People and coding agents can edit the same JSON project. No After Effects install, paid plugin or model API is needed.

## Astra FX 1.0

Both Codex and Claude can use the same local command line or optional MCP tools. The browser graph editor still edits single-shot motion curves. The 1.0 features run in the timeline renderer. Use generated inputs only during preparation.

### Run Tidal

Install Python 3.10+, FFmpeg with libx264 and AAC, and ffprobe. In a virtual environment at the repository root, run

```sh
python -m pip install -r requirements.txt
python engine.py capabilities
python engine.py demo local/tidal
```

Use a fresh directory. [tidal.py](tidal.py) draws a moving koi and makes synthetic water sounds. The demo copies [tidal.json](tidal.json) beside the generated inputs, renders a preview, exports transparent frames, renders the final video and checks the output. The renderer receives the encoded fish clip. Only the verifier uses the known outline to measure accuracy.

- **Astra-FX-v10-Tidal.mp4** shows the finished six-second composite.
- **Astra-FX-v10-Breakdown.mp4** shows the 12 fps source, estimated matte, 24 fps cutout and final grade together.
- **alpha/pass.json** describes a reusable 24 fps RGBA sequence. Layer numbers and frame numbers start at zero.

### Shared agent interface

These commands operate on the generated project. To make changes, copy its JSON beside the original and use a fresh output path for every revision.

```sh
python engine.py validate local/tidal/tidal.json
python engine.py sample local/tidal/tidal.json --frame 65
python engine.py preview local/tidal/tidal.json local/tidal/check.mp4
python engine.py pass local/tidal/tidal.json local/tidal/cutout --layer 3
python engine.py render local/tidal/tidal.json local/tidal/take-2.mp4
```

Each stdout event is one JSON object. Check the exit status and the final event. Validation checks structure. Rendering additionally checks local inputs, frame counts and available tools. The revision identifies the canonical JSON using SHA-256. It excludes asset contents, installed fonts and software versions. A capability flag reports executable discovery only. On a timeline, preview uses the original processing geometry and downsizes the encoded result to at most 640 pixels on the long side. This preserves pixel measurements but does not eliminate flow analysis time.

The same actions handle legacy single-shot JSON, 0.5–1.0 timelines and 0.7 Blender scene JSON. For a shot, append `--source generated.mp4` to preview or render. For a Blender scene, the destination is a new directory of PNGs. Use the existing analysis, sound indexing and licensed-host commands below for those specialized operations.

#### Optional local MCP server

Install `python -m pip install -r requirements-mcp.txt` in a local environment. Configure a stdio client to launch that environment's Python executable with the absolute path to [agent_server.py](agent_server.py), then `--root` and a trusted local project directory. For example, to serve the demo directory from a shell at the repository root, run

```sh
python agent_server.py --root local/tidal
```

The process waits for MCP messages on stdin. Use the following tool names in clients that support local stdio. No service is hosted or installed in an account by this repository.

| Tool | Example arguments |
| --- | --- |
| `capabilities` | `{}` |
| `inspect_project` | `{"project":"tidal.json","frame":65}` |
| `render_project` | `{"project":"tidal.json","mode":"preview","output":"draft-2.mp4"}` |
| `export_pass` | `{"project":"tidal.json","layer":3,"output":"alpha-2"}` |

Omit frame for validation. Use mode `render` for final output. Tool paths resolve under the selected root. Use only trusted projects and media. This adapter is a local process, with no remote transport or account pairing. A session with only GitHub read access still needs a runtime for rendering.

### Rotoscoping and optical flow

A 1.0 timeline accepts the 0.9 layer format plus optional `roto` and `flow` objects on each video. Each can be used independently. The following layer takes 12 fps footage into a 24 fps timeline.

```json
{
  "type":"video", "file":"koi.mp4", "start":0, "end":144, "in":0, "opacity":1,
  "flow":{"rate":12,"speed":1,"cuts":[]},
  "roto":{"threshold":34,"softness":12,"feather":0.6,"min_area":0.00012,"max_hole":0.00045}
}
```

- **Automatic matte** — With `"roto":{}`, the renderer estimates a static background from up to 15 evenly spaced frames. It needs at least three source frames and a background visible most of the time at each pixel. Supply `"plate":"empty.png"` inside roto to use a clean background at canvas size instead. Apply this per shot. Camera moves, shadows, stationary subjects, transparency and similar foreground/background colors can cause errors. This is foreground extraction for a locked camera. It does not infer semantic identity or fine hair.
- **Edge controls** — Threshold and softness use RGB byte units. Feather and closing radius `close` are in pixels. The `min_area` and `max_hole` controls are fractions of the canvas. The latter fills small enclosed gaps only and defaults to zero. `largest` selects the largest component. `invert` selects its complement. Existing source alpha is multiplied by the matte. Export a pass to inspect or reuse it before masks, transitions, opacity and color grading.
- **Dense motion** — Set `rate` to the source decode grid in fps. The layer's `in` and local cut indices use that grid. Source position is `in + local_frame * rate * speed / project_fps`. A speed of 0.5 gives half speed. Each listed cut is the first local frame of the next shot. Sampling logs distinguish interpolated frames, repeats and fallback reasons. A missing last neighbor holds the final available sample.
- **Limits** — [dense.py](dense.py) estimates forward and backward motion in a coarse-to-fine pyramid capped at a 320-pixel long side. It checks local consistency, favors one source in unreliable regions and falls back at cuts. Rapid motion, occlusions, noise and very small features can still cause distortions. Set cuts explicitly for ambiguous changes. Use separate layers at hard cuts for automatic plate estimation. The legacy single-shot sampler keeps its original translation model.

### Cinematic grading and motion typography

Put `look` at the top of the timeline after effects, or on a masked adjustment layer after its gain and effects. The following example applies a look to 8-bit SDR RGB.

```json
{"preset":"teal_amber","mix":0.68,"grain":0.009,"vignette":0.38}
```

- Select `neutral`, `teal_amber`, `faded_print`, `silver` or `moonlight`. Adjust exposure, contrast, saturation, temperature, tint and lift. Shadows and highlights use three signed RGB offsets each. Grain is seeded by frame. Set mix to zero for a pixel-exact bypass before encoding.
- An optional `lut` points to a local 3D .cube file with 2–65 samples per axis and red changing fastest. The engine interpolates all eight neighboring colors and honors DOMAIN_MIN and DOMAIN_MAX. Apply LUTs designed for the input color space. There is no automatic log or HDR conversion.
- For animated text, put the text layer below a foreground cutout to make the subject pass in front. Put it above to keep it readable. Use one layer per line. Position is the normalized center. Size, tracking and stroke use pixels. Color and outline use RGB bytes. Set `shadow` from 0 to 1. Use a project-relative TTF or OTF path in `font` for repeatable typography across machines.
- Choose unit `letter`, `word` or `line`. Styles are `rise`, `slide`, `cascade`, `pop` and `fade`. Enter, stagger and exit use frame counts and must fit the layer. The `ease` field accepts named motion modes except custom Bézier. Text supports masks, beat-relative layer timing and 0.9 follow tracks. Letter mode splits Unicode code points. Prefer line mode for joined scripts.

```json
{"type":"text","body":"TIDAL","size":110,"position":[0.5,0.5],"unit":"letter",
 "style":"cascade","enter":18,"stagger":3,"exit":12,"start":0,"end":96,"opacity":1}
```

## Tracking and rhythm 0.9

Use Python 3.10+, NumPy, SciPy, Pillow, FFmpeg with libx264 and AAC, and ffprobe. All of the new features work in timeline JSON and the CLI. The browser graph editor handles individual shots. Blender and After Effects are optional for this example. Keep development synthetic.

```sh
python -m pip install -r requirements.txt
python flight.py --out local/flight
python flight.py --verify local/flight
python timeline.py validate local/flight/flight.json
```

[flight.py](flight.py) generates seven moving landscapes, stereo calibration pulses and wind, a tracking pass, beat markers and a complete editable example. The directory must be new. With no arguments the script chooses a fresh directory under local/. The result is **Astra-FX-v09-Drift.mp4**. The demo checks track coordinates before rendering. Verification decodes the MP4, checks all 288 frames, checks the tracked region against the background and measures the beat grid again after AAC encoding.

To revise the demo, copy flight.json beside the original and edit the copy. Keep its relative asset paths. For example, replace the second video's transition preset with `iris` and change `strength` to 0.8. Then run `python timeline.py render local/flight/revision.json local/flight/take-2.mp4`. The verifier targets the original demo, so use the expected timings for your own changes.

### Subject tracking

```sh
python analyze.py track local/flight/flight-0.mp4 local/flight/follow.json --size 768 432 --fps 24 --frames 72 --box 102 158 80 78
```

The box is x, y, width and height in pixels of the first frame after fitting the video to the canvas. Pick a textured patch between 8 and 512 pixels per side. Use `--start` for the source in point after frame-rate conversion. The tracker searches around predicted motion with normalized grayscale correlation. The default search radius is 32 pixels and the minimum score is 0.68. Adjust `--radius` or `--threshold` for the shot. The search expands after a missed match. Flat patches are rejected.

Add `"follow":"follow.json"` to a still or a layer with a compound mask. Place the graphic and mask at the first tracked position. Later frames add the measured center displacement to those starting coordinates. The layer duration must equal the track length. Width, height and fps must match too. Each editable point contains [center X, center Y, correlation]. A null point hides the layer while its source clock advances. The first point must be present.

Tracking estimates translation from the supplied box. It does not segment a person or estimate rotation, scale or deformation. Similar objects can confuse the tracker. Check the points when appearance changes or a subject exits the frame. Use a new track after a cut.

### Compound masks

A layer accepts either its legacy rectangle or an object like this one in `mask`.

```json
{
  "invert": false,
  "shapes": [
    {"type":"ellipse","feather":0.015,"keys":[
      {"f":0,"points":[[0.2,0.2],[0.6,0.8]],"mode":"sine"},
      {"f":23,"points":[[0.35,0.2],[0.75,0.8]]}
    ]},
    {"type":"polygon","op":"subtract","opacity":0.7,
     "points":[[0.4,0.3],[0.55,0.5],[0.4,0.7]]}
  ]
}
```

- Stack up to 32 antialiased shapes. Start with `add`, then use `add`, `subtract` or `intersect`. Inversion applies to the final mask. Layer opacity and original alpha still apply.
- Use opposite corners for `box` and `ellipse`, or 3–256 ordered vertices for `polygon`. Coordinates are fractions of the canvas and can extend from −2 to 3. A feather of 0.01 uses Gaussian blur with a radius of 1% of the shorter side.
- Set either static `points` or animated `keys`. Keys use layer-local frame numbers, matching vertex counts and built-in easing modes other than custom Bézier. The first and last shapes hold outside the key range.

### Beat timing

```sh
python analyze.py beats local/flight/pulse.wav local/flight/grid.json --fps 24 --bpm 65 190
```

The analyzer measures new spectral energy every 5 ms and fits a steady tempo to the strongest rhythmic events. It reports detected hits in `onsets`, the fitted grid in `beats`, estimated BPM and a periodicity score. The score measures alignment, not a probability. Fewer than four hits or weak evidence returns an empty grid. Varying tempo, weak transients and subdivisions can lead to incorrect timing or half/double tempo. Narrow the BPM range or edit the markers when necessary.

Copy the `beats` array into the 0.9 timeline at the same fps. The demo does this automatically. Layer start/end, top-level effect start/end and mixer cue frame/end accept absolute integer frames or a zero-based beat reference such as `{"beat":3,"offset":-6}`. The offset is in frames. Validation resolves references without rewriting the original JSON. Local adjustment effects and mask keys remain relative to the layer start.

### Cinematic transitions

Place `{"preset":"whip_pan","frames":13,"strength":1,"reverse":false}` in the incoming video layer's `transition` field. For a 13-frame transition centered on the fourth beat, set the incoming start to `{"beat":3,"offset":-6}` and keep the lower video visible through at least six frames after the beat. Both videos advance through the overlap. Endpoint frames contain the exact outgoing and incoming pixels before masks, opacity and encoding.

| Preset | Motion |
| --- | --- |
| `whip_pan` | Horizontal push with directional blur |
| `zoom_burst` | Accelerated push and pull with four zoom samples |
| `light_leak` | Warm light sweep |
| `luma_wipe` | Bright details reveal the next clip first |
| `iris` | Circular reveal with a soft edge |
| `dip_black` | Fade through black at the midpoint |

Use at least three frames. `strength` blends from a smooth dissolve at 0 to the full preset at 1. `reverse` runs the effect backward while keeping shot order. Legacy displacement transitions retain their own distance and waves controls.

## Studio 0.7 and 0.8

Use generated footage only during preparation. Install Python 3.10+, NumPy and Pillow from requirements.txt, FFmpeg with libx264 and AAC, ffprobe, and Blender with Cycles on PATH. This branch was tested with Blender 4.3.2 on CPU. The graph editor still handles individual shots. The new layers, lighting and sound controls live in JSON and run from the command line.

```sh
python -m pip install -r requirements.txt
python studio.py --out local/orbit
python studio.py --verify local/orbit
```

The first run needs a fresh output directory. It creates a five-second title, two transparent passes, ten generated stereo sounds, an index, an editable timeline and **Astra-FX-v07-v08-Orbit.mp4**. The demo checks both streams, compares the preview and full-resolution silhouettes at each frame and compares decoded AAC samples with a separate reference mix. The check targets the bundled example. It expects visible geometry in every frame. Omit both arguments for a new temporary project under local/.

### Blender passes in 0.7

[orbit-scene.json](orbit-scene.json) controls the camera, lights and geometry. The title is a Blender font curve with extrusion, bevels and real depth. A moving sphere passes behind it and crosses in front. One perspective camera and the shared Cycles scene determine all intersections. Background transparency preserves the layers below.

```sh
python stage.py orbit-scene.json local/draft --preview
python stage.py orbit-scene.json local/full
python timeline.py validate orbit-timeline.json
python timeline.py render orbit-timeline.json local/title.mp4
```

- Set width, height, fps and frames using the timeline limits. Use 1–256 render samples. Preview uses up to two samples and a 480-pixel long side. Timing stays unchanged. Increasing samples reduces grain and increases render time. Cycles output can vary slightly between runs.
- Camera `position` and `target` are XYZ vectors, with Y up and Z toward the viewer in the example. `lens` uses millimeters. Set both `focus` in scene units and `aperture` as an f-number for depth of field. Each area light has a position, target, linear RGB color in 0–1, power and size.
- Object types include `text`, `cube`, `ring` and `sphere`. Use rotation in XYZ degrees and positive XYZ scale. The optional text font path must point to a local TTF or OTF within the scene directory. Materials support color, roughness, metallic and emission. Set `holdout` to true to cut a transparent silhouette out of a pass with an occluding object.
- Animate position, target, scale or rotation with keys such as `[{"f":0,"v":[0,0,6],"mode":"sine"},{"f":23,"v":[1,0,8]}]`. Frames are local, integer and zero-based. Values hold outside the keyed range. The default curve is ease. Named motion modes are supported except custom Bézier.
- The timeline accepts a `scene` layer pointing to a 0.7 scene file and a `sequence` layer pointing to a pass.json beside RGBA images numbered 00000.png onward. Each pass must match timeline dimensions, fps and the layer's frame count exactly. Both support opacity and masks. See [orbit-timeline.json](orbit-timeline.json) and [studio.json](studio.json). A scene layer renders on every run. Use a sequence to reuse a pass.

### Stereo cues in 0.8

A 0.8 timeline retains the existing optional audio master and supports a `mix` object. See [soundmix.py](soundmix.py) for the mixer. To change a cue, copy local/orbit/studio.json to local/orbit/take.json, edit the copy and run the following commands.

```sh
python soundmix.py mix local/orbit/take.json local/orbit/take.wav
python timeline.py render local/orbit/take.json local/orbit/take.mp4
```

- The demo generates air, rise, blade, impact, sub, tick, sweep, electric, reverse and fall sounds using reproducible noise and synthesized transients. These are development fixtures. They confer no private inventory approval.
- To index generated assets, provide a manifest like `{"hit":{"file":"hit.wav","source_or_permission":"Generated test transient"}}` beside the files. Run `python soundmix.py index local/orbit/sounds.json local/orbit/index-v2.json`. The indexer fully decodes each asset to stereo 48 kHz, rejects invalid or silent sounds and records sample counts and SHA-256 content hashes. The mixer rejects changed files. Re-index after a revision. Keep files relative to the manifest and inside its directory.
- In `mix`, set `library` to the index path. Each cue needs `id` and output `frame`. Optional controls are exclusive `end`, `offset_ms`, `gain_db`, `fade_in_ms`, `fade_out_ms` and stereo balance `pan` from −1 to 1. Cues overlap and follow output time independently of speed ramps. Each timeline position rounds to the nearest sample. Cue duration follows the remaining source, trimmed to the window. Fades must fit the resulting sound.
- `master_db` adjusts the separate audio master before summing. The linked stereo sample-peak limiter uses 5 ms blocks and an 80 ms recovery time. `ceiling_db` defaults to −2 dBFS. Check compressed audio separately for intersample peaks. This offline mixer keeps decoded sounds and the mix in memory, so use short clips.

### Optional native After Effects worker

This path requires a compatible licensed host. Only simulated host calls have been tested here. The Blender and audio demos work independently. [ae-smoke.json](ae-smoke.json) is a built-in blur test. For each required native effect, use a separate job with the exact installed match name, numeric parameter indices or match names, numeric values and a normalized test region. Use a new empty host project for every job. Keep all generated projects outside Git.

1. Prepare a synthetic moving target with `python ae_worker.py prepare ae-smoke.json local/ae-test`. Optionally append `--pass-dir local/orbit/beauty` for the generated Blender sequence.
2. On the licensed machine, configure an output module template named `Astra PNG RGBA` for a full-size PNG sequence with straight RGB plus alpha and zero-based numbering. Enable script file writing for the trusted script. Open a new empty unsaved project. Review and run the generated local/ae-test/build.jsx via File → Scripts → Run Script File. It creates control and effect compositions from the same source, checks the requested match name and records host and effect versions. Save no other items in this job. Close the generated project before rendering.
3. Run `python ae_worker.py render local/ae-test`. If needed add `--aerender` followed by the trusted executable path. The worker renders both compositions and compares visible RGBA differences in the requested region. At least two frames must meet the per-frame minimum pixel count and channel threshold. Missing host, load evidence, frames, effects or insufficient changes block the job.
4. Review result/report.json and the rendered images for the intended effect, missing assets and license marks. A passing measurement is a review candidate only. The result/effect/pass.json can feed a matching synthetic sequence layer. The worker never updates readiness records.

The worker covers a single effect with static numeric controls per test. Complex suites may need custom setups. A scene-transfer bridge such as BlenderAe2 needs a separate camera round trip. No installers, vendor plugins or licenses are bundled. See [Adobe rendering options](https://helpx.adobe.com/after-effects/desktop/render-and-export/automate-rendering/automated-rendering-network-rendering.html) and the [After Effects scripting reference](https://ae-scripting.docsforadobe.dev/general/application/).

## Visual effects 0.6

Run the entire synthetic comparison from the repository root after installing the dependencies below. The first command checks the manifest. The second creates both source clips, renders the timeline and writes a silent side-by-side video. Each chapter lasts two seconds. The last chapter combines five effects.

```sh
python timeline.py validate effects-demo.json
python showcase.py
```

The script prints a new directory under `local/`. Look for `Astra-FX-v06-Comparison.mp4` and the full-frame `result.mp4` there. To choose a fresh directory, use `python showcase.py --out local/orbit-test`. To revise a timeline, copy the JSON in that folder under a new name, keep paths relative to the JSON and run `python timeline.py render local/orbit-test/revision.json local/orbit-test/revision.mp4`.

For **one shot**, use [effects-shot.json](effects-shot.json). It extends a 0.4 motion project with `"version":"0.6"` and a required `effects` array. Run these commands after generating the synthetic sources in `local/orbit-test`.

```sh
python astra.py validate effects-shot.json
python astra.py sample effects-shot.json --frame 30
python astra.py preview effects-shot.json local/orbit-test/orbit-a.mp4 local/orbit-test/draft.mp4
python astra.py render effects-shot.json local/orbit-test/orbit-a.mp4 local/orbit-test/shot.mp4
```

In the graph editor choose **Edit stack**, select a filter and click **+ Add**. Edit the array, then **Apply** and **Export JSON**. Applying upgrades an older editable shot to 0.6. Undo restores the previous revision. The browser shows the motion draft only. Use the Python preview for effects. The renderer applies them in list order after the existing camera and glow tracks. An empty array preserves the original look.

For **layers**, [effects-demo.json](effects-demo.json) extends the 0.5 timeline with the same version and required array. The top-level stack runs after compositing. An adjustment layer may also have its own stack. That stack runs after gain, before opacity and masking, with frame zero at the layer start.

### Effect controls

A stack holds up to 128 entries. Each entry needs a `type`. Optional fields include `params`, `enabled` (default true), `mix` (0–1, default 1), `start` (inclusive, default 0) and `end` (exclusive, default duration). A disabled effect or zero mix leaves the working pixels unchanged. Video encoding can still introduce differences.

```json
[
  {"type":"camera_shake","start":12,"end":30,"params":{"seed":42,"decay":6}},
  {"type":"bloom","mix":{"from":0,"to":1,"ease":"sine"},"params":{"strength":1.5}}
]
```

Use constants or `from` and `to` ramps for mix and scalar controls. Ramps need two or more active frames and reach the final value on the last active frame. The optional easing mode defaults to `ease` and accepts all named motion modes except custom Bézier. Paths, RGB colors and integer seeds are static. Distances use fractions of the shorter image side. Angles use degrees. See [fxspec.py](fxspec.py) for each scalar's minimum, maximum and default.

| Type | Controls and behavior |
| --- | --- |
| `directional_blur` | `length`, `angle`. Zero degrees smears horizontally. |
| `bloom` | `threshold`, `knee`, `radius`, `strength`. Soft highlight selection in linear light feeds four blur scales. |
| `rgb_split` | `distance`, `angle`. Move red and blue in opposite directions. |
| `lens` | Signed radial `strength` around the center. |
| `displacement` | `distance`, `waves`, `phase` in cycles. Animate phase for a single-image warp. |
| `chromatic_aberration` | Radial `strength` shifts red and blue most at the edges. |
| `energy_stroke` | Required `path` of 2–256 normalized [x,y] points. Animate `progress` by path length. Set `tail`, `color`, `width`, `halo` and `intensity`. |
| `impact_flash` | `strength`, `color` and exponential `decay` time in seconds. Starts on the first active frame. |
| `camera_shake` | `amplitude`, `rotation`, `frequency`, `decay` rate per second and repeatable `seed`. |
| `grade` | `exposure` in stops, `contrast` around 18% gray, `saturation`, `temperature` and `tint`. Defaults are neutral. |

For a **two-clip displacement transition**, add `"transition":{"frames":12,"distance":0.09,"waves":4}` to the incoming video layer. A lower video must cover all 12 frames from the incoming start. The renderer warps the lower composite and incoming pixels in opposite directions, then blends them. The first frame uses the lower image. The last uses the new clip, subject to its alpha, mask and opacity. Both sources keep advancing. The audio master stays on the timeline clock.

This is a CPU renderer for 8-bit SDR RGB. Bloom and grading use sRGB transfer functions internally. Strong grades can clip and very large blur lengths are limited to 97 samples. The effects are original implementations. Native After Effects plugins, a verified SFX collection and real-footage approval remain separate work.

## Try the graph

Check out the selected branch with an authorized GitHub account. Open **editor/index.html** locally in a modern desktop browser. Keep the editor folder together. The editor has a built-in six-second example that matches [ramp.json](ramp.json).

1. Press Space to play. Load a generated test video to replace the test graphic. It stays on the device.
2. Select Zoom at frame 20. The blue incoming and white outgoing controls share a tangent. Drag either one to keep the movement smooth across the key. Unlink to change one side independently.
3. Choose Velocity to inspect the signed rate of change. At frame 20 the zoom rate is +0.06 per second. The camera reverses at frame 45.
4. Click the grid or use the arrow keys to scrub. Use **+ Key** to insert a key. Drag a diamond or use the number fields. The first and last keys are pinned in time.
5. Undo with Ctrl/Cmd Z and redo with Ctrl/Cmd Shift Z. Export JSON to keep the revision. Save before closing. Open JSON accepts shots in 0.2 through 0.4 and 0.6. A 0.2 file opens at 1× and exports as 0.3 until motion sampling is selected.

The live view is a muted framing guide. It approximates glow with brightness and omits motion interpolation, motion blur and mirrored borders. Use the Python preview to judge final effects. Browser video seeking depends on codec support. The editor does not upload or bundle your video.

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

Use Python 3.10+ with NumPy, SciPy and Pillow, plus FFmpeg and ffprobe on PATH. Use an FFmpeg build with libx264 and AAC. From a clone, activate a Python virtual environment, then run

```sh
python -m pip install -r requirements.txt
python astra.py validate ramp.json
python astra.py sample ramp.json --frame 20
python astra.py sample ramp.json --frame 48.5
```

Create a six-second synthetic input in a fresh checkout. Use unused filenames for every run and a filesystem that supports hard links. Preview scales to a maximum long side of 640 pixels. Final output uses project dimensions.

```sh
ffmpeg -n -f lavfi -i testsrc2=size=640x360:rate=30:duration=6 -c:v libx264 synthetic-clip.mp4
python astra.py preview ramp.json synthetic-clip.mp4 preview-v1.mp4
python astra.py render ramp.json synthetic-clip.mp4 final-v1.mp4
```

Commands emit newline-delimited JSON on stdout. Progress includes completed and total frame counts. Errors return a nonzero exit status. The sample command reports source time, channel values and signed velocity per second. The renderer emits a mapping event with the source rate and repeated-frame count. To migrate an older edit without changing its easing, run

```sh
python astra.py upgrade impact.json migrated.json
```

## ChatGPT, Codex, Claude Code and Gemini

Open the selected branch in an agent with repository access and ask “Run a synthetic preview and ask me what to add.” The project uses [the same optional choices](AGENTS.md). Answer in ordinary language, give just one value, or say “skip”. For development, you can also choose the next feature separately. A feature proposal does not enable an effect in the renderer.

### Optional synthetic demo settings

Run these from the repository root after installing the dependencies. The first command only lists the current settings and limits. Choose one of the remaining commands for each preview.

```sh
python demo.py --list
python demo.py
python demo.py --ask
python demo.py --set zoom=1.15 glow=0.4 speed=0.5 title_opacity=0.7
```

In a terminal, `--ask` accepts space- or comma-separated name=value pairs. Press Enter, type `skip` or `use defaults` to keep all values, or enter `glow=skip zoom=1.15` to change just zoom. In unattended runs use `--set` for explicit choices. A noninteractive `--ask` uses defaults. Errors stop the run before output creation.

| Preview | Optional settings |
| --- | --- |
| Motion | zoom and speed in multiples, x and y as fractions of the frame, roll in degrees, shake, glow and threshold |
| Motion sampling | interpolation, object_shutter and shutter in degrees, samples as a whole number |
| Layers | title_opacity and foreground_opacity from 0 to 1, gain on the masked adjustment |

Each run writes two independent JSON files and verified MP4 previews in a new `local/astra-demo-*/` folder. Motion values are constant across the example shot. Layer settings affect only the separate layer preview. Increasing speed extends the generated input. Camera blur requires a moving camera, positive shutter and multiple samples. The demo never reads a clip supplied by the user. For an existing project, edit a separate JSON revision following AGENTS.md.

## Motion sampling in 0.4

Use [motion.json](motion.json) or select **Render sampling → Motion** in the editor. Only Python preview and render synthesize motion. The example runs at 60 fps. Generate an original one-second moving bar with a silent test track, then check the output.

```sh
python -c "from test_interpolation import fixture, Path; fixture(Path('bar.mp4'))"
python astra.py validate motion.json
python astra.py sample motion.json --frame 45
python astra.py preview motion.json bar.mp4 bar-preview.mp4
python astra.py render motion.json bar.mp4 bar-final.mp4
```

Format 0.4 retains the seven tracks below and requires three extra fields.

| Field | Meaning |
| --- | --- |
| `interpolation` | `"nearest"` or `"motion"`. Both use the source average frame rate as a constant grid, up to 240 fps. |
| `object_shutter` | 0–360 degrees, zero for nearest. Five temporal samples follow trusted motion before camera blur. Exposure scales with speed, up to one source interval. |
| `cuts` | Increasing positive integer source indices, e.g. `[15]` blocks synthesis between source frames 14 and 15. Edit in JSON. The editor preserves this list. Use `[]` for automatic checks only. |

Source position comes from the speed integral in `TimeMap`. The sampler rejects broad exposure changes and marked cuts before matching. It estimates a single translation by phase correlation and checks alignment in both directions on changed pixels. A confident pair is warped to the requested subframe. Conflicts, static pairs and cuts select the nearest clean endpoint, with ties going to the later frame. A missing final neighbor holds the last valid sample. Requiring another whole source frame fails.

Automatic boundaries are heuristic. Mark known cuts, especially visually similar scenes. Crossing objects, complex rotations, occlusion, low contrast and detailed static backgrounds can cause fallback or artifacts. This is a CPU translation model. It does not verify any commercial plugin. VFR timing is approximated by a constant grid.

The `mapping` event estimates repeats and skips on the rounded grid before decoding. Its last index can be one past the available source at the tail. The `sampling` event counts interpolated outputs, consecutive reuse of a sample, object-blurred outputs and fallbacks by reason. Counts may overlap. They describe timing decisions before camera and glow, not comparisons of compressed pixels.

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

The first audio stream remains at original speed from time zero, trimmed to the output duration if long enough. This is useful for a music edit. Dialogue and embedded action sounds may go out of sync. In versions 0.1–0.3 the renderer decodes variable-rate footage onto a constant-rate grid. It chooses the nearest available sample for a speed ramp and can reuse or skip frames. A 60 fps source at 0.5× can supply every frame of a 30 fps output. A 30 fps source at 0.5× will repeat frames. Legacy projects retain their original nearest sampling. The browser uses playback-rate changes and seeks for an approximate muted preview. Use the Python render for frame checks.

## Layers 0.5 · offline CLI

[Layers](layers.json) is a separate timeline manifest. Use it from a terminal in Codex or Claude Code. The graph editor and `astra.py` handle individual shots through 0.6. To use a motion pass in the timeline, render that shot first and reference its file as a video layer. The timeline never changes the input files.

```sh
python timeline.py validate layers.json
python test_timeline.py
python timeline.py render layers.json local/layers-preview.mp4
```

The fixture generator creates two synthetic shots, a title, a solid foreground and a test marker in a fresh `local/layers/` directory. It refuses to overwrite fixtures. Run it once. Use a new MP4 name for each revision. The validate command checks the manifest structure. Render also checks local asset access, stream lengths, output dimensions, frame count and audio duration.

- Set `width`, `height`, `fps` and `frames` as for a shot. Use local files under the manifest directory. The optional soundtrack is specified by `audio` (a relative path or `null`). Its first audio stream starts at timeline zero. Short tracks are padded with silence and long ones trimmed. Embedded shot audio is ignored.
- Stack `layers` from back to front over black. Each uses an inclusive `start` and exclusive `end` in project frames, `opacity` from 0 to 1 and an optional `mask` in normalized canvas coordinates [left, top, right, bottom]. A hard rectangular mask multiplies the visual alpha.
- A `video` layer uses `file` and `in`, measured after conforming to project fps. Its exclusive source out is `in + end - start`. Shots are center-cropped to fill the frame. A short shot prevents publication.
- An `image` layer uses a still `file` with optional embedded alpha. Its top-left moves linearly from `from` to `to` (two fractions of the canvas, x then y) over its visible frames. The image retains its pixel dimensions. Pre-render titles as transparent PNGs.
- An `adjustment` layer applies `gain` from 0 to 4 to the RGB composite below it, clipped to 8 bits before mixing. Layers above it remain unaffected.

Current limits include rectangular masks, linear still movement, one master track and no direct timeline UI. Use a trusted local project. This compositor is independent of vendor plugins.

## Scope and tests

The motion CLI renders one continuous shot from the start, center cropped to fill the output, with the first audio track re-encoded if available. It runs on CPU. Version 0.4 adds independent object blur. Reverse playback remains future work. The offline timeline supports Blender passes. Use generated local fixtures. Keep source clips, credentials and renders out of Git.

Run `python -m unittest -v` for motion, migration, validation and FFmpeg tests. With Node 18+ installed the suite also compares browser and Python curve calculations. Run `node test_editor.js` to exercise the editor handlers with a minimal simulated document. Check the layout, playback and download in a real browser before a release.

Legacy fixtures remain available in push.json (0.2) and impact.json (0.1). The CLI accepts both formats. Run upgrade to make an editable 0.3 copy.
