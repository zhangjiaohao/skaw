from __future__ import annotations

from typing import Any, Dict, List, Optional


ToolResult = Dict[str, Any]


def success_result(
    *,
    tool: str,
    result_type: str,
    data: Optional[Dict[str, Any]] = None,
    artifacts: Optional[List[Dict[str, Any]]] = None,
    text: str = "",
) -> ToolResult:
    return {
        "ok": True,
        "tool": tool,
        "type": result_type,
        "data": data or {},
        "artifacts": artifacts or [],
        "text": text,
        "error": None,
    }


def error_result(*, tool: str, error: str, result_type: str = "error") -> ToolResult:
    return {
        "ok": False,
        "tool": tool,
        "type": result_type,
        "data": {},
        "artifacts": [],
        "text": "",
        "error": error,
    }
