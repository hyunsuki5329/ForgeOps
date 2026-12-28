"""Require a changed candidate and new failure evidence before another repair."""

import re

from .local_diff import LocalPatchError


class RecoveryPolicy:
    def __init__(self, max_repairs):
        if type(max_repairs) is not int or max_repairs < 0:
            raise LocalPatchError("BUDGET_INPUT_INVALID")
        self.max_repairs = max_repairs
        self.trees = set()
        self.hypotheses = set()
        self.initial_hypothesis = None
        self.signatures = set()
        self.awaiting_candidate = False

    def register_initial_hypothesis(self, hypothesis):
        """A supplied initial guess is not itself a repair attempt."""
        if (self.initial_hypothesis is not None or self.signatures or not isinstance(hypothesis, str)
                or not hypothesis.strip() or len(hypothesis) > 2048):
            raise LocalPatchError("REPAIR_PROPOSAL_INVALID")
        self.initial_hypothesis = " ".join(hypothesis.casefold().split())

    def register_tree(self, tree_id):
        if not isinstance(tree_id, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", tree_id):
            raise LocalPatchError("REPAIR_TREE_INVALID")
        self.trees.add(tree_id)

    def observe_failure(self, signature):
        if not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{64}", signature):
            raise LocalPatchError("REPAIR_SIGNATURE_INVALID")
        if signature in self.signatures:
            raise LocalPatchError("REPEATED_FAILURE")
        if len(self.hypotheses) >= self.max_repairs:
            raise LocalPatchError("BUDGET_REPAIR_EXCEEDED")
        self.signatures.add(signature)
        self.awaiting_candidate = True

    def accept_candidate(self, hypothesis, tree_id):
        if not self.awaiting_candidate or not self.trees:
            raise LocalPatchError("REPAIR_FEEDBACK_UNAVAILABLE")
        if not isinstance(hypothesis, str) or not hypothesis.strip() or len(hypothesis) > 2048:
            raise LocalPatchError("REPAIR_PROPOSAL_INVALID")
        normalized = " ".join(hypothesis.casefold().split())
        if tree_id in self.trees:
            raise LocalPatchError("NO_PROGRESS")
        if normalized == self.initial_hypothesis or normalized in self.hypotheses:
            raise LocalPatchError("REPEATED_HYPOTHESIS")
        self.register_tree(tree_id)
        self.hypotheses.add(normalized)
        self.awaiting_candidate = False
