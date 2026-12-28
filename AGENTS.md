# Working on Astra FX

- Work from the repository root. Read README.md for command arguments, format and current limits.
- For an edit, create a new JSON revision in local/ or the requested project folder. Keep the original file intact. Do not change the renderer to tune a single shot.
- Use ramp.json for a v0.3 starting point. Place keys on the relevant track only. For continuous motion through an intermediate key, use auto on both adjacent segments. Inspect velocity just before and after important keys.
- For retiming edit tracks.speed. Check source_seconds at beat anchors and at the last sample. Audio stays on output time. Report skipped or repeated frames and avoid claiming optical flow. Use motion.link_key for linked slopes, then validate.
- Run python astra.py validate PROJECT.json and python astra.py sample PROJECT.json --frame 45 with the actual project and impact frame. Use python astra.py preview PROJECT.json INPUT.mp4 OUTPUT.mp4 before the final render. Use new filenames. Confirm frame count, dimensions, duration and expected audio with ffprobe.
- The preview graphic approximates effects. Report what you actually rendered. If footage or a requested feature is unavailable, describe the gap and keep any useful work.
- Keep private footage, renders, third-party installers and secrets out of commits.
- For engine changes keep motion.py and editor/curves.js consistent. Run python -m unittest -v and node test_editor.js. Keep ramp.json in sync with the object in editor/demo.js. Preserve 0.1 and 0.2 import compatibility.
