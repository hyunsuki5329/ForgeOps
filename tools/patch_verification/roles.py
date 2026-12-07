"""Read-only candidate analysis and Main-issued approval for a local verification."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from uuid import uuid4

from tools.lifecycle_trace.model import canonical_hash
from .local_diff import LocalPatchError, PreparedPatch, _read, _resource
from .model import sha256_bytes
from .verdict import compare_checks


@dataclass(frozen=True)
class Candidate:
    base: str
    base_tree: str
    changed_tree: str
    patch_sha256: str
    paths: tuple[str, ...]

    def facts(self):
        return {**asdict(self), "paths": list(self.paths)}


@dataclass(frozen=True)
class Approval:
    candidate: Candidate
    profile: str
    test_dir: str

    def facts(self):
        return {**self.candidate.facts(), "profile": self.profile, "test_dir": self.test_dir}


def propose(prepared: PreparedPatch) -> Candidate:
    """Part reads the two immutable Git trees without changing either index."""
    directory = prepared.git_dir
    base_tree = _read(directory, "rev-parse", prepared.base_commit + "^{tree}").decode().strip()
    raw = _read(directory, "diff-tree", "-r", "--no-commit-id", "--no-renames", "--name-only",
                "-z", base_tree, prepared.changed_tree, "--")
    paths = tuple(_resource(path.decode("utf-8")) for path in raw.split(b"\0") if path)
    return Candidate(prepared.base_commit, base_tree, prepared.changed_tree, prepared.patch_sha256, paths)


def _matches(candidate, prepared):
    return (candidate.base, candidate.base_tree, candidate.changed_tree, candidate.patch_sha256,
            candidate.paths) == (prepared.base_commit, prepared.base_tree, prepared.changed_tree,
                                 prepared.patch_sha256, prepared.paths)


def observe(handoffs, ref, actor, code, facts):
    if ref in handoffs:
        raise LocalPatchError("DUPLICATE_ROLE_EVIDENCE")
    handoffs[ref] = {"actor": actor, "code": code, "facts": facts,
                     "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}


class PatchRun:
    def __init__(self, base, allowed_paths, profile, test_dir):
        self.base = base
        self.allowed = frozenset(allowed_paths)
        self.profile = profile
        self.test_dir = test_dir
        self.approval = None
        self.started = False
        self.handoffs = {}
        token = uuid4().hex.upper()
        self.identities = {k: prefix + token for k, prefix in
                           (("task_id", "TASK-"), ("run_id", "RUN-"), ("correlation_id", "CORR-"))}
        observe(self.handoffs, "EVID-TASK", "MAIN", "TASK_ACCEPTED",
                {"base": base, "allowed_paths": sorted(self.allowed), "profile": profile, "test_dir": test_dir})

    def approve(self, candidate, prepared, diff):
        if (self.approval is not None or self.base != candidate.base or not _matches(candidate, prepared)
                or candidate.patch_sha256 != sha256_bytes(diff) or not candidate.paths
                or not self.allowed.issuperset(candidate.paths)):
            raise LocalPatchError("CANDIDATE_SCOPE_MISMATCH")
        observe(self.handoffs, "EVID-PROPOSAL", "PART", "CANDIDATE_PROPOSED", candidate.facts())
        self.approval = Approval(candidate, self.profile, self.test_dir)
        observe(self.handoffs, "EVID-APPROVAL", "MAIN", "CANDIDATE_APPROVED", self.approval.facts())
        return self.approval

    def begin_work(self, approval, prepared):
        if (approval is None or approval is not self.approval or self.started
                or not _matches(approval.candidate, prepared)):
            raise LocalPatchError("WORK_APPROVAL_MISMATCH")
        self.started = True
        observe(self.handoffs, "EVID-WORK-START", "WORK", "WORK_STARTED", approval.facts())

    def finish_work(self, report):
        if self.started:
            observe(self.handoffs, "EVID-WORK-RESULT", "WORK", "WORK_RESULT_RECORDED",
                    {"proposed_status": report["status"], "reason": report["reason"],
                     "checks_sha256": canonical_hash(report["checks"]),
                     "changed_tree": self.approval.candidate.changed_tree})

    def decide(self, report, oracle):
        if report["status"] == "PASSED":
            try:
                if not self.started or "EVID-WORK-RESULT" not in self.handoffs:
                    raise LocalPatchError("WORK_EVIDENCE_INCOMPLETE")
                accept_pass(report, oracle)
            except LocalPatchError as error:
                report.update(status="INCONCLUSIVE", reason=error.code)
        observe(self.handoffs, "EVID-DECISION", "MAIN", "DECISION_RECORDED",
                {"status": report["status"], "reason": report["reason"],
                 "work_result_ref": "EVID-WORK-RESULT" if self.started else None})


def accept_pass(report, oracle):
    """Main regrades independent observations before accepting Work's proposed pass."""
    checks = report["checks"]
    names = ["existing_before", "existing_after", "regression_before", "regression_after",
             "oracle_before", "oracle_after"]
    if (oracle is None or report.get("oracle_policy_sha256") != oracle.digest
            or [c["check"] for c in checks] != names or report["cleanup"]["git_workspace"] != "REMOVED"
            or any(c["reason"] != "CHECK_EXECUTED" or c["cleanup"] != "REMOVED" for c in checks)):
        raise LocalPatchError("WORK_EVIDENCE_INCOMPLETE")
    verdict = compare_checks({c["check"]: c["cases"] for c in checks[:4]})
    if verdict["status"] != "PASSED" or any(report.get(k) != value for k, value in verdict.items()):
        raise LocalPatchError("WORK_CHECK_EVIDENCE_MISMATCH")
    transitions = oracle.confirm_transitions(checks[-2:])
    if transitions != report.get("oracle_transitions"):
        raise LocalPatchError("WORK_ORACLE_EVIDENCE_MISMATCH")
