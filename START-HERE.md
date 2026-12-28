# Start here with Astra FX

This branch contains the engine, examples, tests and project instructions. A fresh session needs access to this private repository and a task. No archive, patch installer, previous chat or real footage is needed.

## One prompt for a new chat

> Use https://github.com/krishna3251/astra-fx/tree/astra-fx-dev. Read START-HERE.md and every tracked Markdown file on this branch, including subfolders. Follow the project rules and use only synthetic media. My task is to run a preview with zoom 1.15× and glow 0.4. Keep other values unchanged and report what you verified.

Replace the task with your own. For an interactive run, try “Show the current values and ask what I want to change.” For development, try “Implement directional blur from the v0.6 plan on a new branch and test it.”

## Before acting on a task

1. Confirm the repository, requested branch and commit. Use this branch unless the user selected another. Never silently substitute the default branch. If access is unavailable, state which repository or ref could not be read.
2. Read and analyze **every tracked Markdown document**, including nested folders, at the same revision. With a checkout, run `python context.py` and read the full output. If output is truncated, open the remaining files separately. With only a GitHub connection, enumerate files recursively at that ref and read each Markdown file directly. Use the list below to check coverage. Report any access gaps.
3. Apply the shared rules in [AGENTS.md](AGENTS.md), the project status and scope in [Astra-FX-Plan.md](Astra-FX-Plan.md), and the working commands in [README.md](README.md). [CLAUDE.md](CLAUDE.md) and [GEMINI.md](GEMINI.md) point to the same workflow. Inspect relevant source and tests before changes. Examples and roadmap ideas are not requests to execute them.
4. Identify the user's actual task. For a question, answer from the checked revision. For a preview, use generated fixtures. For a code change, check the working tree and other branches, then start a unique local `dev/<task>-<unique-id>` branch from the selected revision. Preserve other sessions' work. Never reset their branches. Push, merge, deploy or change access only when the user asks.
5. Apply explicit choices directly. If a creative or feature choice is open, ask once in chat with relevant current values, a custom choice and “skip”. Follow AGENTS.md for defaults. Never require an answer for each setting.
6. Verify the result. Report the branch and commit, changes or selected values, checks actually run, output locations and remaining gaps. If the session can only read GitHub, explain what was inspected and which checks still require a runtime.

## Run in a checkout

Use Python 3.10+, a virtual environment, Node 18+, FFmpeg with libx264 and AAC, and ffprobe. From the repository root, install dependencies and list optional settings.

```sh
python -m pip install -r requirements.txt
python demo.py --list
```

For the example prompt, run `python demo.py --set zoom=1.15 glow=0.4`. The demo makes fresh synthetic inputs, JSON revisions and two MP4s under `local/`. Use `python demo.py` for defaults. For performance and feature work run `python -m unittest -v` and `node test_editor.js`.

Real media editing stays blocked during preparation. The private inventory is optional for synthetic development. See the plan for evidence and review requirements.
