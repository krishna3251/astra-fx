---
name: zoom-punch
description: Measure one zoom punch around a hard cut and transfer it to an aligned local clip with EffectCraft 0.27.0. Use when asked to match a reference zoom transition.
---

Locate zoom_punch.py in the Astra FX checkout or two directories above this skill in the plugin installation. Use absolute paths for media and a fresh output directory under the user's local/ folder. Keep footage, keys, binaries and all rendered results out of version control.

1. Check effectcraft-cli --version, FFmpeg and the Python requirements. Ask for any missing input. Use punch_demo.py only when a synthetic demo is requested.
2. Check both videos with ffprobe. They must be short constant-rate excerpts of equal dimensions, frame rate and length. The target should already cut on the same frame. Preserve originals.
3. Run python "<root>/zoom_punch.py" "<reference>" "<clip>" "<out>". The script analyzes only the reference, then calls the real CLI. Keep the generated project and its source together locally.
4. Read motion.json and inspect strip.png, both impact frames, handles and compare.mp4. Report the estimated cut, peak, timing, blur and exposure differences. If tracking fails, request a clearer or shorter reference. Never substitute a preset or a different renderer.
5. Share the side-by-side video privately. For further editing use the EffectCraft MCP server or the local project. Confirm the command schemas before changing properties.
