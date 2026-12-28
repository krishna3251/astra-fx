"""Run an actual local MCP client/server round trip when the optional SDK is installed."""
import importlib.util
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec("mcp"),"Optional mcp package required")
class AgentAPI(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sp.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=96x64:rate=12:duration=1",
                    "-c:v","libx264",str(root/"test.mp4")],check=True)
            doc = dict(version="1.0",width=96,height=64,frames=6,fps=24,audio=None,effects=[],
                       layers=[{"type":"video","file":"test.mp4","in":0,"start":0,"end":6,
                                "flow":{"rate":12},"opacity":1}])
            (root/"test.json").write_text(json.dumps(doc))
            script = Path(__file__).with_name("agent_server.py").resolve()
            config = StdioServerParameters(command=sys.executable,args=[str(script),"--root",tmp])
            async with stdio_client(config) as (reader,writer), ClientSession(reader,writer) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual({t.name for t in tools.tools},
                                 {"capabilities","inspect_project","render_project","export_pass"})
                async def call(name,**params):
                    response = await session.call_tool(name,params)
                    self.assertFalse(response.isError,response.content)
                    return response.structuredContent["events"]
                caps = await call("capabilities")
                self.assertEqual(caps[0]["engine"],"1.0")
                data = await call("inspect_project",project="test.json",frame=1)
                self.assertEqual(data[0]["layers"][0]["source_position"],.5)
                for mode in ("preview","render"):
                    events = await call("render_project",project="test.json",mode=mode,output=mode+".mp4")
                    self.assertEqual(events[0]["revision"],data[0]["revision"])
                    self.assertTrue((root/(mode+".mp4")).is_file())
                await call("export_pass",project="test.json",output="alpha",layer=0)
                self.assertTrue((root/"alpha"/"00005.png").is_file())
                for dest in ("../escape.mp4","render.mp4"):
                    result = await session.call_tool("render_project",dict(project="test.json",output=dest))
                    self.assertTrue(result.isError)
