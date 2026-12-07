"""Local-only snapshot, baseline, and context-pack primitives."""

from .model import SnapshotBundle, SnapshotEntry, SnapshotError

__all__ = [
    "SnapshotBundle",
    "SnapshotEntry",
    "SnapshotError",
    "create_snapshot",
    "verify_snapshot",
]


def __getattr__(name):
    # Reading a validated path from the model does not require a schema engine.
    if name in {"create_snapshot", "verify_snapshot"}:
        from . import snapshot
        return getattr(snapshot, name)
    raise AttributeError(name)
