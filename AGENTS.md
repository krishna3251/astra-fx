# Working on Astra FX

For ChatGPT, Codex, Claude Code, Gemini and other agents, start at [START-HERE.md](START-HERE.md). Before acting on a task, read and analyze all tracked Markdown on the requested revision, including nested files. Run `python context.py` in a checkout or read the GitHub tree at that commit. Apply relevant rules to the user's task, respect scoped instructions and check the code for current behavior. Do not execute examples just because they appear in documentation.

Use a separate development branch for changes. Keep the selected source branch and other contributors' work intact. No pushes, merges, deployments or access changes without a request.

## Working rules

- During engine preparation, use only generated fixtures. Keep all user media untouched until the private inventory is verified, reviewed and a separate editing brief is received. Never commit readiness records.
- Follow the optional choices below in every supported agent. A skipped setting never changes media permissions, inventory requirements or publishing approval.
- Work from the repository root. Read README.md for command arguments, format and current limits.
- For an edit, create a new JSON revision in local/ or the requested project folder. Keep the original file intact. Do not change the renderer to tune a single shot.
- Use motion.json for 0.4 motion tests or ramp.json for the 0.3 demo. Place keys on the relevant track only. For continuous motion through an intermediate key, use auto on both adjacent segments. Inspect velocity just before and after important keys.
- For retiming edit tracks.speed. Check source_seconds at beat anchors and at the last sample. Audio stays on output time. Report actual sampling counters separately from mapping estimates. The translation model fits one motion per pair. Use motion.link_key for linked slopes, then validate.
- Run python astra.py validate PROJECT.json and python astra.py sample PROJECT.json --frame 45 with the actual project and impact frame. Use python astra.py preview PROJECT.json INPUT.mp4 OUTPUT.mp4 before the final render. Use new filenames. Confirm frame count, dimensions, duration and expected audio with ffprobe.
- The preview graphic approximates effects. Report what you actually rendered. If footage or a requested feature is unavailable, describe the gap and keep any useful work.
- Keep private footage, renders, third-party installers and secrets out of commits.
- For 1.0 timelines, use engine.py or the optional local MCP interface in README.md. Run `python engine.py capabilities`, validate and sample the JSON, then preview before final render. Verify the frame and audio clocks and report actual sampling counts. For the synthetic Tidal fixture, `python engine.py demo local/tidal` performs these steps in a fresh directory.
- For 0.5 timelines use python timeline.py validate layers.json and python -m unittest -v test_timeline. The graph editor accepts individual shots only.
- For engine changes keep motion.py and editor/curves.js consistent. Run python -m unittest -v and node test_editor.js. Keep ramp.json in sync with the object in editor/demo.js. Preserve 0.1–0.3 import compatibility.

## Optional choices for all agents

For an open-ended demo or development request, ask **one short question in chat** before choosing additions. Show only relevant current values. Let the user choose any combination, type a custom request, or skip everything. Reuse answers already given. When the task is clear, the user says “use defaults” or “don't ask”, or the run is unattended, proceed without a questionnaire. Skip means keep the current values and continue the requested work. If no task was selected, just show available options.

- **Synthetic preview** — Check `python demo.py --list` first. For example, “What would you like to change? Zoom is 1×, glow is 0, speed is 1× and title opacity is 100%. Pick any values or say ‘skip’.” Translate natural-language answers into named options. For “zoom 1.15, title 70%, skip the rest” run `python demo.py --set zoom=1.15 title_opacity=0.7`. For defaults run `python demo.py`. The terminal's `--ask` is for humans. Never prompt twice.
- **An existing synthetic project** — Read its actual JSON first. Ask about the relevant frame and value together if needed. Keep every unspecified track, key and layer intact in a new revision. Demo controls apply only to the two bundled examples.
- **Feature development** — Ask “What should I add next? Directional blur, bloom, 3D titles, audio cues, a custom feature, or skip?” Offer only relevant choices from the plan and identify unfinished features as proposals. Work only on the selected scope. If the user skips feature selection, continue any requested checks without adding a feature.
- If a value is invalid or incompatible, explain the limit and ask only for a correction to that value when interactive. Never silently clamp or change another setting. Report what changed and which preview or tests verified it.
