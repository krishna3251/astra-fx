# Astra FX · Zoom punch

Copy one zoom punch from a reference onto an already cut clip. Python measures the motion. EffectCraft builds editable keyframes and renders the right side of a silent comparison. The [original renderer](RENDERER.md) remains available.

## Install

Use Python 3.10+, FFmpeg with libx264, and [EffectCraft 0.27.0](https://github.com/storytold/effectcraft/releases/tag/v0.27.0). Put effectcraft-cli on PATH. From this checkout in a virtual environment run

```sh
python -m pip install -r requirements.txt
effectcraft-cli --version
```

- Claude Code — launch `claude --plugin-dir .` here and invoke `/astra-fx:zoom-punch`. The plugin includes a headless MCP server.
- Codex — run `codex mcp add effectcraft -- effectcraft-cli mcp --headless` once. Copy `skills/zoom-punch` into `.agents/skills/` in your working project, start Codex and invoke `$zoom-punch` with the Astra FX checkout path and both input paths.

## Example

```sh
python punch_demo.py local/input
python zoom_punch.py local/input/reference.mp4 local/input/clip.mp4 local/review
```

Skip the first command for your own videos. Use a fresh output directory. Open `compare.mp4` with the reference on the left. The folder also contains `motion.json`, `strip.png`, `commands.json`, `punch.ecproj` and `render.mp4`. Keep the source at its original path. Never commit media, projects, keys or binaries.

## Limits

Use two short, even-sized constant-FPS clips with matching geometry, duration and cut timing. Maximum 300 frames and 100 megapixels per clip in total. Use textured shots with steady handles and one distinct hard cut. Subject motion or flashes can fool tracking. Position is in pixels relative to center, rotation in clockwise degrees and easing is normalized zoom progress. Blur and brightness are estimates. The tool does not infer hidden editor settings or transfer audio.
