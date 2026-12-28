# Astra FX development plan

Use [START-HERE.md](START-HERE.md) at the start of each session. This plan travels with the code. Inspect the selected revision for newer work before choosing a task.

## Progress on dev/v06-effects-e8f69c1

- **v0.3** introduced editable motion curves, linked handles, retiming and the single-shot browser editor. The original GitHub baseline was [3fa1f7d](https://github.com/krishna3251/astra-fx/commit/3fa1f7d518a6aa5d773acbf42468ee123079dd5c).
- **v0.4** implements fractional sampling, motion interpolation with a nearest-frame fallback, cut protection and independent object blur. One translation per frame pair limits complex motion. Preserve legacy projects.
- **v0.5** includes the offline timeline with video in/out points, image layers, rectangular masks, opacity, masked gain and master audio. Use the CLI for layers.
- **v0.6** builds on [astra-fx-dev at e8f69c1](https://github.com/krishna3251/astra-fx/commit/e8f69c1752c487b551825bf6ad51f3aec903da6c). Shared ordered effects run on single shots, masked adjustments and complete timelines. The browser can edit and export shot stacks. Python renders the pixels. See [the guide](README.md#visual-effects-06).
- **Synthetic verification** covered 56 Python tests, including 14 effects tests, and Node editor handlers. The 22-second comparison decoded at 1360×556, 24 fps, 528 frames with no audio. All ten individual chapters and the combined example changed visible pixels. Separate encoded tests covered audio duration, transition endpoints, shot preview and full render. In a separate 24-to-60 fps orbit shot, the motion sampler detected conflicting motion at 48 fractional positions. It produced 0 interpolated frames, 48 fallbacks and 35 repeats. The comparison stays at native 24 fps.
- **Agent workflow** includes pause, freeze and JSON reload fixes plus 15 optional synthetic demo settings. See `python demo.py --list`. Use the same workflow in a new account without prior conversation history.
- **Open checks** include independent readback of JSON downloaded to disk in a live browser. Simulated handler tests and in-memory reloads are separate evidence. No native After Effects integration or verified sound library is bundled.

## Roadmap and acceptance checks

Only implement requested work. For open-ended development, offer the next relevant choices from this table and allow a custom request or skip. Keep an example JSON project, synthetic tests, results and limitations for each change.

| Milestone | Work | Acceptance test before advancing |
| --- | --- | --- |
| v0.4 · Motion | Preserve fractional source time. Add scene boundaries, motion interpolation, confidence checks for conflicting motion and a fallback to the nearest clean frame. Add object blur separately from camera blur. | Use a moving bar, crossing shapes, a one-frame flash and hard cuts. A 30→60 fps test needs genuinely intermediate positions. Count repeats and fallback frames. No interpolated frame may cross a cut. |
| v0.5 · Layers | Add shot in/out points, masks, track order, alpha compositing, adjustment layers and an audio master clock. | Two synthetic shots cut on the selected frame. A foreground shape hides a moving title. Audio timing stays within one output frame. |
| v0.6 · Effects | Add bloom, directional blur, RGB split, lens distortion, displacement transitions, chromatic aberration, energy strokes, impact flashes, camera shake and grading. | Bypass is pixel-neutral in the working image. No hard black edges, unexpected clipping or randomness between repeat runs. |
| v0.7 · 3D text | Drive Blender from project data. Support actual extruded text, camera transforms, lighting, depth, occlusion and transparent passes. | An original title passes behind a moving test shape with matching perspective. Preview and final agree on frame timing. |
| v0.8 · Audio and host support | Index approved audio assets, add cue points, gain, fades and a limiter. Add an optional After Effects worker for genuine plugins on a compatible licensed host. | Verify each audio asset decodes. Isolated synthetic jobs show that each required effect actually changes the intended region. Missing host features must produce an explicit failure. |
| Integration | Add reproducible presets, a command-line capability report, revision IDs and optional private Cutview progress. | Both agents can open the same JSON, change one property and reproduce the expected values and timing. No uploads or cross-account sharing by default. |

The next planned milestone is v0.7. Start with a synthetic extruded title and a transparent Blender pass. The v0.6 CPU effects operate on 8-bit frames. They do not establish compatibility with commercial effects or authorize real-media edits.

## Real media and inventory

During preparation, use generated test fixtures for all development and tests. Do not open, download, preview, edit, render or deploy real footage or audio, including release assets. Keep footage, renders, licenses, installers, credentials and private readiness records out of Git. Do not remove requirements to pass a check.

Real editing requires the owner to confirm the complete list, every required sound and AE plugin to be added and verified, review of that evidence and a separate approved editing brief. Missing evidence blocks real editing only. Skip and defaults apply to creative choices only.

- **Sound effects** — Proposed categories include transitions, impacts, risers, falls, blade sounds, electric accents, low-frequency hits, reverse sounds, typography ticks and ambience. For every required sound, record an approved local path, source or usage permission, and a successful decode check. These are categories to fill, not sounds bundled with this repository.
- **After Effects** — The six original download labels were Twixtor, Sapphire, Deep Glow 2, Saber, RSMB Motion Vector AOVs and BlenderAe2. BlenderAe2 transfers scene data. Confirm whether that bridge is required. The other candidates in the inventory come from earlier roadmap discussions. For suites such as Sapphire, identify every required effect by name.
- **Native verification** — Record the product and version, compatible application, plugin load result and a successful isolated test on synthetic material. For a transfer bridge, test a camera round trip. Do not store license keys. A downloaded file or an entry in a catalog is insufficient.
- **Independent equivalents** — Only count an independent implementation after Krishna explicitly accepts it for that named requirement. Record the implementation, tests and approval. Keep its label distinct from the vendor plugin.
- **Installers** — Use official sources on a compatible licensed host. Never run unverified downloads or redistribute installers.

## Progress across sessions

Update this plan with verified development progress, remaining gaps and the next step when the code changes. Record the starting revision and checks in the handoff. If the authorized private readiness.json is available, update its development record separately and preserve inventory evidence. Keep it outside Git. Never manufacture an approval, copy private records into a different account or require these records for synthetic tests.

Run `python check_readiness.py` for the default blocked status when no private record is provided. An authorized owner can pass a private path with `python check_readiness.py /path/to/readiness.json`. Exit code 1 means blocked. The checker reviews recorded evidence and file presence only. It cannot validate a license or run host plugins. A passing check means ready for review and never starts an edit.
