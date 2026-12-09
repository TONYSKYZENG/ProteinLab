"""Coding-agent file tools for `usr/tmp/` (RW) and `lib/` / `doc/` / `task` / `testbed` (RO).

Requirements:
- `/usr/tmp` (`<project_root>/usr/tmp/`): full CRUD, search & replace, line-based
  view, line-range edit/delete, and line-based insert.
- `/lib`, `/doc`, current task, and testbed files: strictly read-only full read,
  search, and line-range read.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional


class FileToolsManager:
    """Thread-safe coding-agent file operations."""

    def __init__(self, project_root: Optional[Path] = None) -> None:
        self.project_root = (
            project_root if project_root is not None else Path(__file__).resolve().parent.parent
        )
        self.tmp_root = self.project_root / "usr" / "tmp"
        self.tmp_root.mkdir(parents=True, exist_ok=True)
        self._file_lock = threading.RLock()

    # ------------------------------------------------------------------
    # Path Resolution & Safety
    # ------------------------------------------------------------------

    def _resolve_tmp_path(self, rel_path: str, allow_root: bool = False) -> Path:
        cleaned = rel_path.strip().lstrip("/")
        if cleaned.startswith("usr/tmp/"):
            cleaned = cleaned[len("usr/tmp/"):]
        elif cleaned == "usr/tmp":
            cleaned = ""
        if not cleaned and not allow_root:
            raise ValueError("Path inside usr/tmp/ cannot be empty.")
        target = (self.tmp_root / cleaned).resolve()
        tmp_resolved = self.tmp_root.resolve()
        if target != tmp_resolved and tmp_resolved not in target.parents:
            raise PermissionError(f"Path traversal outside usr/tmp/ is forbidden: '{rel_path}'.")
        return target

    @staticmethod
    def _slice_lines(text: str, start_line: Optional[int], end_line: Optional[int]) -> Dict[str, Any]:
        lines = text.splitlines(keepends=False)
        total = len(lines)
        s = 1 if start_line is None else max(1, int(start_line))
        e = total if end_line is None else min(total, int(end_line))
        if total == 0:
            return {"total_lines": 0, "start_line": 1, "end_line": 0, "content": ""}
        if s > e:
            return {"total_lines": total, "start_line": s, "end_line": e, "content": ""}
        numbered = [f"{idx}: {lines[idx - 1]}" for idx in range(s, e + 1)]
        return {
            "total_lines": total,
            "start_line": s,
            "end_line": e,
            "content": "\n".join(numbered),
            "raw_content": "\n".join(lines[s - 1 : e]),
        }

    # ------------------------------------------------------------------
    # 1. Read/Write Operations on `usr/tmp/`
    # ------------------------------------------------------------------

    def tmp_list_files(self, subdir: str = "") -> List[str]:
        with self._file_lock:
            base = self._resolve_tmp_path(subdir, allow_root=True)
            if not base.exists():
                return []
            out: List[str] = []
            for p in sorted(base.rglob("*")):
                if p.is_file():
                    out.append(str(p.relative_to(self.tmp_root)))
            return out

    def tmp_read_file(
        self, path: str, start_line: Optional[int] = None, end_line: Optional[int] = None
    ) -> Dict[str, Any]:
        with self._file_lock:
            target = self._resolve_tmp_path(path)
            if not target.is_file():
                raise FileNotFoundError(f"usr/tmp/{path} does not exist.")
            text = target.read_text(encoding="utf-8")
            res = self._slice_lines(text, start_line, end_line)
            res["path"] = str(target.relative_to(self.tmp_root))
            return res

    def tmp_write_file(
        self, path: str, content: str, overwrite: bool = True, append: bool = False
    ) -> Dict[str, Any]:
        with self._file_lock:
            target = self._resolve_tmp_path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and not overwrite and not append:
                raise FileExistsError(f"usr/tmp/{path} already exists and overwrite=False.")
            if append and target.exists():
                existing = target.read_text(encoding="utf-8")
                target.write_text(existing + content, encoding="utf-8")
            else:
                target.write_text(content, encoding="utf-8")
            lines = target.read_text(encoding="utf-8").splitlines()
            return {
                "path": str(target.relative_to(self.tmp_root)),
                "bytes": target.stat().st_size,
                "total_lines": len(lines),
            }

    def tmp_delete_file(self, path: str) -> Dict[str, Any]:
        with self._file_lock:
            target = self._resolve_tmp_path(path)
            if not target.exists():
                raise FileNotFoundError(f"usr/tmp/{path} does not exist.")
            if target.is_dir():
                raise IsADirectoryError(f"usr/tmp/{path} is a directory.")
            target.unlink()
            return {"deleted": path}

    def tmp_replace_text(
        self, path: str, target: str, replacement: str, count: int = -1
    ) -> Dict[str, Any]:
        with self._file_lock:
            fp = self._resolve_tmp_path(path)
            if not fp.is_file():
                raise FileNotFoundError(f"usr/tmp/{path} does not exist.")
            text = fp.read_text(encoding="utf-8")
            occurrences = text.count(target)
            if occurrences == 0:
                raise ValueError(f"Target string not found in usr/tmp/{path}.")
            if count is not None and int(count) >= 0:
                new_text = text.replace(target, replacement, int(count))
                replaced = min(occurrences, int(count))
            else:
                new_text = text.replace(target, replacement)
                replaced = occurrences
            fp.write_text(new_text, encoding="utf-8")
            return {
                "path": str(fp.relative_to(self.tmp_root)),
                "replaced_count": replaced,
                "total_lines": len(new_text.splitlines()),
            }

    def tmp_edit_lines(
        self,
        path: str,
        start_line: int,
        end_line: int,
        new_content: str = "",
    ) -> Dict[str, Any]:
        """Replace or delete (if `new_content == ''`) 1-based inclusive line range [start_line, end_line]."""
        with self._file_lock:
            fp = self._resolve_tmp_path(path)
            if not fp.is_file():
                raise FileNotFoundError(f"usr/tmp/{path} does not exist.")
            lines = fp.read_text(encoding="utf-8").splitlines()
            n = len(lines)
            s = int(start_line)
            e = int(end_line)
            if s < 1 or e < s or s > n:
                raise ValueError(f"Invalid line range [{s}, {e}] for file with {n} lines.")
            e = min(e, n)
            replacement_lines = new_content.splitlines() if new_content != "" else []
            updated = lines[: s - 1] + replacement_lines + lines[e:]
            fp.write_text("\n".join(updated) + ("\n" if updated else ""), encoding="utf-8")
            return {
                "path": str(fp.relative_to(self.tmp_root)),
                "edited_range": [s, e],
                "total_lines": len(updated),
            }

    def tmp_insert_lines(self, path: str, line: int, content: str) -> Dict[str, Any]:
        """Insert `content` before 1-based `line` (or at EOF if `line == total_lines + 1`)."""
        with self._file_lock:
            fp = self._resolve_tmp_path(path)
            if not fp.is_file():
                raise FileNotFoundError(f"usr/tmp/{path} does not exist.")
            lines = fp.read_text(encoding="utf-8").splitlines()
            n = len(lines)
            pos = int(line)
            if pos < 1 or pos > n + 1:
                raise ValueError(f"Insert line {pos} out of bounds [1, {n + 1}].")
            insert_lines = content.splitlines()
            updated = lines[: pos - 1] + insert_lines + lines[pos - 1 :]
            fp.write_text("\n".join(updated) + ("\n" if updated else ""), encoding="utf-8")
            return {
                "path": str(fp.relative_to(self.tmp_root)),
                "inserted_at": pos,
                "inserted_lines": len(insert_lines),
                "total_lines": len(updated),
            }

    def tmp_search(
        self, pattern: str, path: Optional[str] = None, regex: bool = False
    ) -> List[Dict[str, Any]]:
        with self._file_lock:
            if path:
                files = [self._resolve_tmp_path(path)]
            else:
                files = [p for p in sorted(self.tmp_root.rglob("*")) if p.is_file()]
            return self._search_files(files, self.tmp_root, pattern, regex)

    # ------------------------------------------------------------------
    # 2. Strictly Read-Only Operations on `lib/`, `doc/`, `task`, `testbed`
    # ------------------------------------------------------------------

    @staticmethod
    def _is_chinese_doc_path(path: Path, base_dir: Path) -> bool:
        """Return True if `path` resides inside a Chinese-locale subdirectory (e.g. `zh_cn/`)."""
        try:
            rel_parts = path.resolve().relative_to(base_dir.resolve()).parts
        except Exception:
            rel_parts = path.parts
        return any(part.lower() in {"zh_cn", "zh-cn", "zh_tw", "zh-tw"} for part in rel_parts)

    def _scope_roots(
        self,
        scope: str,
        current_task_path: Optional[Path] = None,
        current_testbed_path: Optional[Path] = None,
    ) -> Dict[str, List[Path]]:
        sc = scope.strip().lower()
        roots: Dict[str, List[Path]] = {}
        if sc in ("lib", "all"):
            lib_dir = self.project_root / "lib"
            if lib_dir.is_dir():
                roots["lib"] = [
                    p
                    for p in sorted(lib_dir.rglob("*.py"))
                    if p.is_file() and not self._is_chinese_doc_path(p, lib_dir)
                ]
        if sc in ("doc", "all"):
            doc_dir = self.project_root / "doc"
            if doc_dir.is_dir():
                roots["doc"] = [
                    p
                    for p in sorted(doc_dir.rglob("*"))
                    if p.is_file() and not self._is_chinese_doc_path(p, doc_dir)
                ]
        if sc in ("task", "all"):
            task_files: List[Path] = []
            if current_task_path and current_task_path.is_file():
                task_files.append(current_task_path)
            else:
                for d in (self.project_root / "task" / "presets", self.project_root / "usr" / "task"):
                    if d.is_dir():
                        task_files.extend(p for p in sorted(d.glob("*.py")) if not p.name.startswith("_"))
            roots["task"] = task_files
        if sc in ("testbed", "all"):
            tb_files: List[Path] = []
            if current_testbed_path and current_testbed_path.is_file():
                tb_files.append(current_testbed_path)
            else:
                for d in (self.project_root / "testbed" / "presets", self.project_root / "usr" / "testbed"):
                    if d.is_dir():
                        tb_files.extend(p for p in sorted(d.glob("*.py")) if not p.name.startswith("_"))
            roots["testbed"] = tb_files
        if not roots:
            raise ValueError(f"Unknown read-only scope '{scope}'. Use lib, doc, task, testbed, or all.")
        return roots

    def readonly_list(
        self,
        scope: str = "all",
        current_task_path: Optional[Path] = None,
        current_testbed_path: Optional[Path] = None,
    ) -> Dict[str, List[str]]:
        roots = self._scope_roots(scope, current_task_path, current_testbed_path)
        return {
            k: [str(p.relative_to(self.project_root)) for p in v]
            for k, v in roots.items()
        }

    def readonly_read(
        self,
        scope: str,
        path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
        current_task_path: Optional[Path] = None,
        current_testbed_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        roots = self._scope_roots(scope, current_task_path, current_testbed_path)
        candidates = [p for plist in roots.values() for p in plist]
        req = path.strip().lstrip("/")
        matched: Optional[Path] = None
        for cand in candidates:
            rel = str(cand.relative_to(self.project_root))
            if rel == req or cand.name == req or rel.endswith(f"/{req}"):
                matched = cand
                break
        if matched is None:
            raise FileNotFoundError(
                f"Read-only file '{path}' not found in scope '{scope}'."
            )
        text = matched.read_text(encoding="utf-8")
        res = self._slice_lines(text, start_line, end_line)
        res["path"] = str(matched.relative_to(self.project_root))
        res["read_only"] = True
        return res

    def readonly_search(
        self,
        pattern: str,
        scope: str = "all",
        path: Optional[str] = None,
        regex: bool = False,
        current_task_path: Optional[Path] = None,
        current_testbed_path: Optional[Path] = None,
    ) -> List[Dict[str, Any]]:
        roots = self._scope_roots(scope, current_task_path, current_testbed_path)
        files = [p for plist in roots.values() for p in plist]
        if path:
            req = path.strip().lstrip("/")
            files = [
                f for f in files if str(f.relative_to(self.project_root)) == req or f.name == req
            ]
        return self._search_files(files, self.project_root, pattern, regex)

    @staticmethod
    def _search_files(
        files: List[Path], root: Path, pattern: str, regex: bool
    ) -> List[Dict[str, Any]]:
        matches: List[Dict[str, Any]] = []
        compiled = re.compile(pattern) if regex else None
        for fp in files:
            if not fp.is_file():
                continue
            try:
                lines = fp.read_text(encoding="utf-8").splitlines()
            except Exception:
                continue
            rel = str(fp.relative_to(root))
            for idx, line in enumerate(lines, start=1):
                hit = bool(compiled.search(line)) if compiled is not None else (pattern in line)
                if hit:
                    matches.append({"path": rel, "line": idx, "text": line})
        return matches
