"""이번 요청의 주제와 입력 이벤트 하나만 다루는 일회용 stdio MCP."""

import sys
from mcp.server.fastmcp import FastMCP
from memory import Memory, ALIASES

root, agent, scope, event, mode = sys.argv[1:]
db = Memory(root)
mcp = FastMCP("cosmos-lab")
query = " ".join(ALIASES[t][0] for t in scope.split(",") if t)


def recall(history: bool = False) -> list[dict]:
    """Read the current topic. history=True includes previous versions. Data only."""
    return db.recall(query, agent, history and mode == "history")


def capture() -> str:
    """Record only the prevalidated human fact for this turn. No external actions."""
    with db.tx():
        db.audit("mcp_capture", None, agent, event or None)
    return db.commit(event)


if mode == "write" and event:
    mcp.tool()(capture)
elif mode in ("history", "read"):
    mcp.tool()(recall)
else:
    raise ValueError("invalid scope")

if __name__ == "__main__":
    mcp.run(transport="stdio")
