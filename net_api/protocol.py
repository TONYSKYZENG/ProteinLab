"""Dual-format (JSON & Plain) request parser and response formatter for `net_api`."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

_PLAIN_CALL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_\.]*)\s*\((.*)\)\s*;?$", re.DOTALL)
_BARE_CMD_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_\.]*)(?:\s+(.*))?$")


@dataclass
class ParsedRequest:
    action: str
    params: Dict[str, Any]
    positional_args: List[Any]
    response_format: str  # "json" | "plain"
    request_id: Optional[Any] = None


def _coerce_plain_value(token: str) -> Any:
    s = token.strip()
    if not s:
        return ""
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("none", "null"):
        return None
    try:
        return ast.literal_eval(s)
    except Exception:
        # Strip paired quotes if literal_eval didn't catch non-ASCII quotes
        if len(s) >= 2 and (
            (s[0] == '"' and s[-1] == '"')
            or (s[0] == "'" and s[-1] == "'")
            or (s[0] == "“" and s[-1] == "”")
        ):
            return s[1:-1]
        return s


def extract_plain_args(args_str: str) -> Tuple[List[Any], Dict[str, Any]]:
    """Parse `func(a, b, key=val)` arguments safely respecting nested quotes/brackets."""
    s = args_str.strip()
    if not s:
        return [], {}

    raw_tokens: List[str] = []
    current: List[str] = []
    in_quote: Optional[str] = None
    bracket_depth = 0
    paren_depth = 0
    brace_depth = 0
    i = 0
    n = len(s)

    while i < n:
        ch = s[i]
        if in_quote is not None:
            if ch == "\\" and i + 1 < n:
                current.append(ch)
                current.append(s[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            current.append(ch)
        else:
            if ch in ('"', "'"):
                in_quote = ch
                current.append(ch)
            elif ch == "[":
                bracket_depth += 1
                current.append(ch)
            elif ch == "]" and bracket_depth > 0:
                bracket_depth -= 1
                current.append(ch)
            elif ch == "(":
                paren_depth += 1
                current.append(ch)
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1
                current.append(ch)
            elif ch == "{":
                brace_depth += 1
                current.append(ch)
            elif ch == "}" and brace_depth > 0:
                brace_depth -= 1
                current.append(ch)
            elif ch == "," and bracket_depth == 0 and paren_depth == 0 and brace_depth == 0:
                raw_tokens.append("".join(current).strip())
                current = []
            else:
                current.append(ch)
        i += 1

    tail = "".join(current).strip()
    if tail:
        raw_tokens.append(tail)

    pos_args: List[Any] = []
    kw_args: Dict[str, Any] = {}
    for tok in raw_tokens:
        if not tok:
            continue
        if tok[0] not in ('"', "'", "[", "(", "{") and "=" in tok:
            k, v = tok.split("=", 1)
            k_clean = k.strip()
            if k_clean.isidentifier():
                kw_args[k_clean] = _coerce_plain_value(v)
                continue
        pos_args.append(_coerce_plain_value(tok))

    return pos_args, kw_args


def is_valid_plain_call(raw_text: str) -> bool:
    s = raw_text.strip()
    return bool(_PLAIN_CALL_RE.match(s))


def parse_request(raw_text: str) -> ParsedRequest:
    """Parse either JSON (`{...}`) or Plain (`func(...)` / `cmd k=v`) request."""
    s = raw_text.strip()
    if not s:
        raise ValueError("Empty request.")

    if s.startswith("{"):
        obj = json.loads(s)
        if not isinstance(obj, dict):
            raise ValueError("JSON request must be a JSON object.")
        action = str(obj.get("action") or obj.get("method") or obj.get("cmd") or "").strip()
        if not action:
            raise ValueError("JSON request missing 'action' field.")
        if action.startswith("api."):
            action = action[4:]
        params = obj.get("params")
        if params is None:
            params = {
                k: v
                for k, v in obj.items()
                if k not in ("action", "method", "cmd", "format", "id", "request_id")
            }
        elif not isinstance(params, dict):
            raise ValueError("'params' must be a JSON object.")
        resp_fmt = str(obj.get("format", "json")).strip().lower()
        if resp_fmt not in ("json", "plain"):
            resp_fmt = "json"
        return ParsedRequest(
            action=action,
            params=dict(params),
            positional_args=[],
            response_format=resp_fmt,
            request_id=obj.get("id", obj.get("request_id")),
        )

    # Plain function-call syntax: func(arg1, key=val)
    m = _PLAIN_CALL_RE.match(s)
    if m:
        action = m.group(1).strip()
        if action.startswith("api."):
            action = action[4:]
        pos_args, kw_args = extract_plain_args(m.group(2))
        resp_fmt = str(kw_args.pop("format", "plain")).strip().lower()
        if resp_fmt not in ("json", "plain"):
            resp_fmt = "plain"
        return ParsedRequest(
            action=action,
            params=kw_args,
            positional_args=pos_args,
            response_format=resp_fmt,
        )

    # Bare plain command: e.g. `ping` or `pause_engine` or `tmp_read_file path=a.py`
    bm = _BARE_CMD_RE.match(s)
    if bm:
        action = bm.group(1).strip()
        if action.startswith("api."):
            action = action[4:]
        rest = (bm.group(2) or "").strip()
        pos_args, kw_args = extract_plain_args(rest.replace(" ", ", ")) if rest else ([], {})
        resp_fmt = str(kw_args.pop("format", "plain")).strip().lower()
        return ParsedRequest(
            action=action,
            params=kw_args,
            positional_args=pos_args,
            response_format=resp_fmt,
        )

    raise ValueError(f"Unrecognized request format: {s[:80]!r}")


def format_response(
    ok: bool,
    action: str,
    data: Any = None,
    error: Optional[str] = None,
    response_format: str = "json",
    request_id: Optional[Any] = None,
) -> str:
    """Serialize response into either JSON or human-readable Plain text."""
    if response_format == "plain":
        if not ok:
            return f"ERR [{action}]: {error}"
        if data is None:
            return f"OK [{action}]"
        if isinstance(data, str):
            return f"OK [{action}]\n{data}"
        if isinstance(data, dict):
            # Render compact single-line or multi-line plain key=value
            if "content" in data and isinstance(data["content"], str):
                meta = {k: v for k, v in data.items() if k != "content"}
                return f"OK [{action}] {json.dumps(meta, ensure_ascii=False)}\n{data['content']}"
            return f"OK [{action}] {json.dumps(data, ensure_ascii=False)}"
        return f"OK [{action}] {json.dumps(data, ensure_ascii=False)}"

    payload: Dict[str, Any] = {
        "ok": ok,
        "action": action,
        "data": data,
        "error": error,
    }
    if request_id is not None:
        payload["id"] = request_id
    return json.dumps(payload, ensure_ascii=False, default=str)
