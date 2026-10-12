"""Run the MCP server over stdio: `python -m drivepulse.mcp`."""

from drivepulse.mcp.server import build_server

if __name__ == "__main__":
    build_server().run()
