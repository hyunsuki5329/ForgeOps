"""Read exact regular blobs from a prepared patch without Git checkout filters."""

from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath
import re

from .local_diff import LocalPatchError, PreparedPatch, _git, _read, _resource


@dataclass(frozen=True)
class SourceFile:
    content: bytes
    executable: bool


@dataclass
class VerificationInputs:
    baseline: dict[str, SourceFile]
    changed: dict[str, SourceFile]
    regressions: dict[str, SourceFile]
    oracle_policy: bytes | None = None


def _tree_entries(patch: PreparedPatch, tree: str) -> dict[str, tuple[str, bool]]:
    entries = {}
    total_bytes = 0
    names = set()
    listing = _read(patch.git_dir, "ls-tree", "-rlz", tree)
    for entry in listing.split(b"\0")[:-1]:
        header, raw_name = entry.split(b"\t", 1)
        mode, kind, oid, size = header.split()
        try:
            name = _resource(raw_name.decode("utf-8"))
        except UnicodeDecodeError as error:
            raise LocalPatchError("SNAPSHOT_PATH_INVALID") from error
        parts = PurePosixPath(name).parts
        if (name.casefold() in names or any(":" in p or p.endswith((".", " "))
                or PureWindowsPath(p).is_reserved() for p in parts)):
            raise LocalPatchError("SNAPSHOT_PATH_INVALID", name)
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise LocalPatchError("SNAPSHOT_FILE_TYPE_UNSUPPORTED", name)
        length = int(size)
        total_bytes += length
        if length > 8 * 1024**2 or total_bytes > 64 * 1024**2 or len(entries) >= 10000:
            raise LocalPatchError("SNAPSHOT_LIMIT_EXCEEDED", name)
        entries[name] = (oid.decode("ascii"), mode == b"100755")
        names.add(name.casefold())
    return entries


def _read_blobs(patch: PreparedPatch, oids: set[str]) -> dict[str, bytes]:
    ordered = sorted(oids)
    request = "".join(oid + "\n" for oid in ordered).encode("ascii")
    result = _git(patch.git_dir, "cat-file", "--batch", data=request)
    if result.returncode:
        raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
    data = result.stdout
    offset = 0
    blobs = {}
    for oid in ordered:
        end = data.find(b"\n", offset)
        header = data[offset:end].split()
        if len(header) != 3 or header[:2] != [oid.encode("ascii"), b"blob"] or not header[2].isdigit():
            raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
        offset = end + 1
        end = offset + int(header[2])
        if data[end:end + 1] != b"\n":
            raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
        blobs[oid] = data[offset:end]
        offset = end + 1
    if offset != len(data):
        raise LocalPatchError("GIT_INPUT_UNAVAILABLE")
    return blobs


def _files(entries, blobs):
    return {name: SourceFile(blobs[oid], executable) for name, (oid, executable) in entries.items()}


def changed_files(patch: PreparedPatch) -> dict[str, SourceFile]:
    """Read the exact candidate tree for the separate upstream CI comparison."""
    entries = _tree_entries(patch, patch.changed_tree)
    blobs = _read_blobs(patch, {oid for oid, _ in entries.values()})
    return _files(entries, blobs)


def verification_inputs(patch: PreparedPatch, test_dir: str) -> VerificationInputs:
    """Keep the original test suite byte-identical and stage new tests separately."""
    prefix = _resource(test_dir).rstrip("/") + "/"
    before = _tree_entries(patch, patch.base_tree)
    after = _tree_entries(patch, patch.changed_tree)
    regressions = set()
    for path in patch.paths:
        if path.startswith(prefix):
            if path in before:
                raise LocalPatchError("PROTECTED_TEST_CHANGED", path)
            if not re.fullmatch(r"test_\w+\.py", PurePosixPath(path).name, flags=re.ASCII):
                raise LocalPatchError("TEST_SUPPORT_CHANGED", path)
            regressions.add(path)
        elif (path.startswith(".github/workflows/") or PurePosixPath(path).name in {
                ".coveragerc", "conftest.py", "Makefile", "pyproject.toml", "pytest.ini",
                "setup.cfg", "setup.py", "tox.ini", "verification-profile.json", "forgeops-oracle.json"}):
            raise LocalPatchError("VERIFICATION_PROFILE_CHANGED", path)
    blobs = _read_blobs(patch, {oid for oid, _ in set(before.values()) | set(after.values())})
    baseline = _files(before, blobs)
    policy = baseline.pop("forgeops-oracle.json", None)
    changed = _files(after, blobs)
    changed.pop("forgeops-oracle.json", None)
    new_tests = {name: changed.pop(name) for name in sorted(regressions)}
    return VerificationInputs(baseline, changed, new_tests, policy.content if policy is not None else None)
