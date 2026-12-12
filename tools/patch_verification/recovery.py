"""Drive separately verified patch attempts from one immutable source commit."""

from argparse import Namespace
import json
import time

from tools.lifecycle_trace.budget import BudgetLimits
from tools.lifecycle_trace.model import atomic_write_bytes, atomic_write_json
from .deadline import work_deadline
from .diagnosis import diagnose
from .local_diff import LocalPatchError, _read, prepare_patch, source_directories
from .oracle import MAX_POLICY_BYTES
from .recovery_policy import RecoveryPolicy
from .repair_proposal import editable_sources, local_server, model_proposal, require_model_safe, revised_patch


MAX_PATCH = 8 * 1024**2


def _bounded_bytes(path, limit):
    with path.open("rb") as handle:
        value = handle.read(limit + 1)
    if len(value) > limit:
        raise LocalPatchError("REPAIR_INPUT_TOO_LARGE")
    return value


def _changed_candidate(args, root, patch, diagnosis, last_check, policy, propose, port, deadline, usage):
    with prepare_patch(args.repo, args.base, patch, args.allow, parent=root) as current:
        policy.register_tree(current.changed_tree)
        sources = editable_sources(current, args.edit, args.allow, args.test_dir)
        remaining_tokens = args.max_generated_tokens - usage["reserved_completion_tokens"]
        remaining_seconds = deadline - time.monotonic()
        if remaining_tokens < 1:
            raise LocalPatchError("BUDGET_TOKEN_EXCEEDED")
        if remaining_seconds <= 0:
            raise LocalPatchError("BUDGET_TIME_EXCEEDED")
        allowance = min(remaining_tokens, 2048)
        usage["model_calls"] += 1
        # If the adapter never returns a receipt, keep the entire reservation charged.
        usage["reserved_completion_tokens"] += allowance
        candidate, tokens = propose(port, args.model, args.task, sources, diagnosis, last_check,
                                    timeout=remaining_seconds, max_tokens=allowance)
        usage["reserved_completion_tokens"] -= allowance - tokens["completion_tokens"]
        for key in ("prompt_tokens", "completion_tokens"):
            usage[key] += tokens[key]
        if not isinstance(candidate, dict) or set(candidate) != {"hypothesis", "files"}:
            raise LocalPatchError("REPAIR_PROPOSAL_INVALID")
        hypothesis = candidate["hypothesis"]
        if not isinstance(hypothesis, str) or not hypothesis.strip() or len(hypothesis) > 2048:
            raise LocalPatchError("REPAIR_PROPOSAL_INVALID")
        require_model_safe(hypothesis)
        revised = revised_patch(current, sources, candidate["files"])
        tree = _read(current.git_dir, "write-tree").decode().strip()
        policy.accept_candidate(hypothesis, tree)
        return revised, hypothesis.strip()


def recover(args, verifier, output_directory, *, propose=model_proposal):
    if (args.max_repairs < 0 or args.max_cost_microunits < 0 or args.max_seconds < 1
            or args.max_commands < 1 or args.max_generated_tokens < 0 or len(args.task) > 8192):
        raise LocalPatchError("BUDGET_INPUT_INVALID")
    deadline = time.monotonic() + args.max_seconds
    with work_deadline(deadline):
        return _run(args, verifier, output_directory, propose, deadline)


def _run(args, verifier, output_directory, propose, deadline):
    port = local_server(args.model_url)
    oracle = None
    if args.oracle is not None:
        if any(args.oracle.resolve().is_relative_to(p) for p in source_directories(args.repo)):
            raise LocalPatchError("ORACLE_MUST_BE_OUTSIDE_WORKTREE")
        oracle = _bounded_bytes(args.oracle, MAX_POLICY_BYTES)
    patch = _bounded_bytes(args.patch, MAX_PATCH)
    root = output_directory(args.repo, args.output)
    pinned_oracle = None
    if oracle is not None:
        pinned_oracle = root / "oracle.json"
        atomic_write_bytes(pinned_oracle, oracle)
    usage = {"repair_attempts":0, "model_calls":0, "prompt_tokens":0, "completion_tokens":0,
             "reserved_completion_tokens":0, "command_calls":0, "cost_microunits":0, "paid_calls":0}
    summary = {"mode":"recover", "base":args.base, "profile":args.profile, "model":args.model,
               "limits":{"repair_attempts":args.max_repairs, "command_calls":args.max_commands,
                         "seconds":args.max_seconds, "generated_tokens":args.max_generated_tokens,
                         "cost_microunits":args.max_cost_microunits},
               "status":"IN_PROGRESS", "stop_reason":None, "attempts":[], "usage":usage}
    summary_path = root / "result.json"
    atomic_write_json(summary_path, summary)
    previous = None
    hypothesis = None
    policy = RecoveryPolicy(args.max_repairs)
    exit_code = 2
    status = "INCONCLUSIVE"
    try:
        while True:
            millis = int(1000 * (deadline - time.monotonic()))
            commands = args.max_commands - usage["command_calls"]
            if millis <= 0:
                raise LocalPatchError("BUDGET_TIME_EXCEEDED")
            if commands <= 0:
                raise LocalPatchError("BUDGET_COMMAND_EXCEEDED")
            attempt_id = f"attempt-{len(summary['attempts']):04d}"
            path = root / (attempt_id + ".diff")
            atomic_write_bytes(path, patch)
            child = Namespace(**vars(args))
            child.patch, child.output, child.oracle = path, root / attempt_id, pinned_oracle
            child.max_repairs = child.max_cost_microunits = 0
            if previous is not None:
                usage["repair_attempts"] += 1
            summary["active_attempt"] = attempt_id
            atomic_write_json(summary_path, summary)
            limits = BudgetLimits(millis, 1, 8, min(6, commands), 0, 0)
            exit_code = verifier(child, limits=limits)
            report = json.loads((child.output / "result.json").read_bytes())
            status = report["status"]
            usage["command_calls"] += report["budget"]["usage"]["command_calls"]
            diagnosis = diagnose(report, previous=previous)
            summary["attempts"].append({"id":attempt_id, "result":attempt_id+"/result.json",
                                        "hypothesis":hypothesis, "diagnosis":diagnosis})
            summary.pop("active_attempt")
            atomic_write_json(summary_path, summary)
            if time.monotonic() >= deadline:
                raise LocalPatchError("BUDGET_TIME_EXCEEDED")
            if not diagnosis["repairable"]:
                summary["stop_reason"] = report["reason"]
                break
            policy.observe_failure(diagnosis["signature"])
            if usage["command_calls"] >= args.max_commands:
                raise LocalPatchError("BUDGET_COMMAND_EXCEEDED")
            check = report["checks"][-1] if report["checks"] else {}
            patch, hypothesis = _changed_candidate(args, root, patch, diagnosis, check, policy, propose,
                                                   port, deadline, usage)
            previous = attempt_id
    except KeyboardInterrupt:
        status, exit_code, summary["stop_reason"] = "CANCELLED", 130, "USER_CANCELLED"
    except LocalPatchError as error:
        summary["stop_reason"] = "BUDGET_TIME_EXCEEDED" if time.monotonic() >= deadline else error.code
        if status != "FAILED":
            status, exit_code = "INCONCLUSIVE", 2
    except (OSError, ValueError):
        status, exit_code, summary["stop_reason"] = "INCONCLUSIVE", 2, "RECOVERY_IO_UNAVAILABLE"
    summary["status"] = status
    atomic_write_json(summary_path, summary)
    print(f"{status} {summary['stop_reason']}  {summary_path}")
    return exit_code
