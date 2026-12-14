"""Apply a user-provided diff in a private Git index against an exact commit."""

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Iterator, Sequence

from tools.snapshot_context.model import SnapshotError, canonical_relative_path
from .deadline import remaining_timeout
from .model import PatchVerificationError, canonical_resource_ref, sha256_bytes


class LocalPatchError(PatchVerificationError):
    def __init__(self, code: str, path: str | None = None):
        super().__init__(code)
        self.path = path


@dataclass(frozen=True)
class PreparedPatch:
    git_dir: Path
    base_commit: str
    base_tree: str
    changed_tree: str
    patch_sha256: str
    paths: tuple[str, ...]


def _git(directory: Path, *args: str, data: bytes = b"") -> subprocess.CompletedProcess:
    # Only the private repository receives write commands. Ignore ambient Git
    # configuration, index overrides, replacement objects and lazy fetches.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", LC_ALL="C")
    try:
        return subprocess.run(["git", "--no-replace-objects", "-C", str(directory), *args],
                              input=data, capture_output=True, env=env, timeout=remaining_timeout("git", 30))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LocalPatchError("GIT_UNAVAILABLE") from error


def _read(directory: Path, *args: str) -> bytes:
    result = _git(directory, *args)
    if result.returncode:
        raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
    return result.stdout


def source_directories(repo):
    protected = {repo.resolve()}
    for flag in ("--show-toplevel", "--absolute-git-dir", "--git-common-dir"):
        found = _git(repo, "rev-parse", "--path-format=absolute", flag)
        if not found.returncode:
            protected.add(Path(os.fsdecode(found.stdout.rstrip(b"\r\n"))).resolve())
    return protected


def _resource(value: str) -> str:
    try:
        path = canonical_resource_ref(value)
        canonical_relative_path(path)
    except (PatchVerificationError, SnapshotError) as error:
        raise LocalPatchError("PATCH_RESOURCE_INVALID") from error
    if any(not c.isprintable() for c in path):
        raise LocalPatchError("PATCH_RESOURCE_INVALID")
    return path


def _touched_paths(directory: Path, base: str, allowed: set[str]) -> tuple[str, ...]:
    raw = _read(directory, "diff", "--cached", "--raw", "-z", "--no-renames",
                "--no-ext-diff", "--no-textconv", base, "--")
    fields = raw.split(b"\0")[:-1]
    paths = []
    for meta, name in zip(fields[::2], fields[1::2], strict=True):
        try:
            path = _resource(name.decode("utf-8"))
        except UnicodeDecodeError as error:
            raise LocalPatchError("PATCH_RESOURCE_INVALID") from error
        if path not in allowed:
            raise LocalPatchError("PATCH_RESOURCE_UNAUTHORIZED", path)
        old_mode, new_mode = meta[1:].split()[:2]
        if not {old_mode, new_mode} <= {b"000000", b"100644", b"100755"}:
            raise LocalPatchError("PATCH_FILE_TYPE_UNSUPPORTED", path)
        paths.append(path)
    if not paths:
        raise LocalPatchError("PATCH_EMPTY")
    return tuple(paths)


def _check_patch_scope(directory: Path, data: bytes, allowed: set[str]) -> None:
    stats = _git(directory, "apply", "--numstat", "-z", "-", data=data)
    if stats.returncode:
        raise LocalPatchError("PATCH_INPUT_INVALID")
    fields = iter(stats.stdout.split(b"\0")[:-1])
    try:
        for row in fields:
            _, _, name = row.split(b"\t", 2)
            paths = (name,) if name else (next(fields), next(fields))
            for raw in paths:
                path = _resource(raw.decode("utf-8"))
                if path not in allowed:
                    raise LocalPatchError("PATCH_RESOURCE_UNAUTHORIZED", path)
    except (UnicodeDecodeError, ValueError, StopIteration) as error:
        raise LocalPatchError("PATCH_INPUT_INVALID") from error


@contextmanager
def prepare_patch(repo: Path, base: str, patch: bytes,
                  allowed_paths: Sequence[str], *, parent: Path | None = None) -> Iterator[PreparedPatch]:
    """Yield a temporary changed tree; never check out or stage in the input repo."""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base):
        raise LocalPatchError("BASE_COMMIT_INVALID")
    if not patch:
        raise LocalPatchError("PATCH_EMPTY")
    allowed = {_resource(path) for path in allowed_paths}
    source = repo.resolve(strict=True)
    objects = _read(source, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    objects_path = os.fsdecode(objects.rstrip(b"\r\n"))
    if "\n" in objects_path or "\r" in objects_path or not Path(objects_path).is_dir():
        raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
    with tempfile.TemporaryDirectory(prefix="forgeops-patch-", dir=parent) as tmp:
        private = Path(tmp)
        object_format = "sha1" if len(base) == 40 else "sha256"
        _read(private, "init", "--bare", "--quiet", "--template=", "--object-format=" + object_format)
        (private / "objects/info/alternates").write_bytes(os.fsencode(objects_path) + b"\n")
        if _git(private, "cat-file", "-t", base).stdout.strip() != b"commit":
            raise LocalPatchError("BASE_COMMIT_INVALID")
        base_tree = _read(private, "rev-parse", base + "^{tree}").decode().strip()
        _read(private, "read-tree", base)
        _check_patch_scope(private, patch, allowed)
        applied = _git(private, "apply", "--cached", "--whitespace=nowarn", "-", data=patch)
        if applied.returncode:
            lines = applied.stderr.splitlines()
            for path in sorted(allowed):
                encoded = path.encode("utf-8") + b":"
                if any(line.startswith((b"error: patch failed: " + encoded, b"error: " + encoded))
                       for line in lines):
                    raise LocalPatchError("PATCH_CONFLICT", path)
            raise LocalPatchError("PATCH_INPUT_INVALID")
        paths = _touched_paths(private, base, allowed)
        tree = _read(private, "write-tree").decode().strip()
        yield PreparedPatch(private, base, base_tree, tree, sha256_bytes(patch), paths)
