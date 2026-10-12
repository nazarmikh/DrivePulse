"""Run the MCP server over stdio with sample data: `python -m drivepulse.mcp`."""

import sys

from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server

if __name__ == "__main__":
    print("drivepulse MCP: serving SAMPLE data, not real telemetry", file=sys.stderr)
    build_server(SampleBackend()).run()
