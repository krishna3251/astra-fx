"""Optional stdio MCP adapter for trusted local Astra FX projects."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import sys
from typing import Literal

from mcp.server.fastmcp import FastMCP

ENGINE = Path(__file__).with_name("engine.py").resolve()


def server(root):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Choose a project directory")
    mcp = FastMCP("astra-fx")

    def path(name):
        file = (root/name).resolve()
        if not name or not file.is_relative_to(root) or file==root:
            raise ValueError("Choose a path inside the project directory")
        return str(file)

    def invoke(*args):
        proc = sp.run([sys.executable,str(ENGINE),*args],cwd=root,capture_output=True,
                      text=True,timeout=7200)
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        if proc.returncode:
            raise ValueError(events[-1].get("message","Engine error") if events else proc.stderr[-600:])
        return {"events":[e for e in events if e["status"]!="rendering"]}

    @mcp.tool()
    def capabilities() -> dict[str, list[dict]]:
        """List available renderers, project versions, transitions, type styles and grades."""
        return invoke("capabilities")

    @mcp.tool()
    def inspect_project(project: str, frame: int | None = None) -> dict[str, list[dict]]:
        """Validate a project or inspect one zero-based frame. Paths are relative to the root."""
        if frame is None:
            return invoke("validate",path(project))
        return invoke("sample",path(project),"--frame",str(frame))

    @mcp.tool()
    def render_project(project: str, output: str, mode: Literal["preview","render"]="preview",
                       source: str | None = None) -> dict[str, list[dict]]:
        """Render a trusted synthetic timeline, shot or scene to a NEW path. Shots require source."""
        args = [mode,path(project),path(output)]
        if source is not None:
            args += ["--source",path(source)]
        return invoke(*args)

    @mcp.tool()
    def export_pass(project: str, output: str, layer: int) -> dict[str, list[dict]]:
        """Export a zero-based timeline video layer with flow and alpha to a new PNG directory."""
        return invoke("pass",path(project),path(output),"--layer",str(layer))

    return mcp


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    server(parser.parse_args().root).run(transport="stdio")
