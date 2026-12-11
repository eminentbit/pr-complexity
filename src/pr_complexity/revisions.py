"""Read the Python files a pull request changes from git (T5).

The pull request is compared with the merge base of the target branch and
the pull request head: the code after the previous merged pull request,
without changes merged into the target branch since the pull request
started, so only the pull request's own changes are judged.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .compare import FileComparison, compare_sources
from .external import Patterns


class GitError(RuntimeError):
    pass


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def merge_base(repo: Path, base: str, head: str) -> str:
    return _git(repo, "merge-base", base, head).strip()


def changed_python_files(repo: Path, base: str,
                         head: str | None) -> list[tuple[str | None, str | None]]:
    """(path before, path after) of each changed .py file; a side is None
    for an added or deleted file. ``head`` None means the working tree."""
    args = ["diff", "--name-status", "-M", "--no-color", base]
    if head is not None:
        args.append(head)
    pairs = []
    for line in _git(repo, *args).splitlines():
        status, *paths = line.split("\t")
        if not any(p.endswith(".py") for p in paths):
            continue
        if status.startswith("R"):
            pairs.append((paths[0], paths[1]))
        elif status == "A":
            pairs.append((None, paths[0]))
        elif status == "D":
            pairs.append((paths[0], None))
        else:
            pairs.append((paths[0], paths[0]))
    return [(b, a) for b, a in pairs
            if (b is None or b.endswith(".py")) and (a is None or a.endswith(".py"))]


def file_at(repo: Path, revision: str | None, path: str | None) -> str | None:
    """The file's text at a revision (None: the working tree)."""
    if path is None:
        return None
    if revision is None:
        file = repo / path
        return file.read_text(encoding="utf-8", errors="replace") if file.exists() else None
    try:
        return _git(repo, "show", f"{revision}:{path}")
    except GitError:
        return None


def compare_revisions(repo: str | Path, base: str, head: str | None = None,
                      patterns: Patterns | None = None) -> list[FileComparison]:
    """Compare every Python file changed between the merge base of ``base``
    and ``head`` and ``head`` (the working tree when ``head`` is None)."""
    repo = Path(repo)
    start = merge_base(repo, base, head or "HEAD")
    comparisons = []
    for old_path, new_path in changed_python_files(repo, start, head):
        before = file_at(repo, start, old_path)
        after = file_at(repo, head, new_path)
        comparisons.append(compare_sources(before, after, new_path or old_path or "", patterns))
    return comparisons
