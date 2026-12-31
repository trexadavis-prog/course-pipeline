"""The human review surface: what a reviewer is shown, and how a verdict enters.

Build-order row 5. Three modules, and the split between them is the design:

* :mod:`~lesson_engine.review.packet` -- reads a run and assembles everything
  one human node shows one reviewer. Pure reading.
* :mod:`~lesson_engine.review.page` -- renders that as one self-contained HTML
  file. No network, no script, nothing deployed.
* :mod:`~lesson_engine.review.desk` -- takes a verdict, refuses it if it does
  not fit the node, writes the person's work first, then hands the run back to
  the engine, which stays the only writer of trajectories, correction pairs,
  blocks and the ledger.
* :mod:`~lesson_engine.review.delivery` -- when a run halts, writes the page
  into the run (mirrored with it) and tells the reviewer where it is through
  the notifier seam. The engine calls it through
  :class:`~lesson_engine.approvals.ReviewDelivery`, never by import.

What this package cannot reach is enforced by the import contract in
``pyproject.toml``, not by convention: no gates, no eval-gate definitions, no
structure schema, no ledger, no orchestrator, no models. The review surface
records human judgement; it never produces the work it is judging.
"""

from __future__ import annotations

from .delivery import REASON_HUMAN_REVIEW, ReviewPageDelivery
from .desk import (
    ENGINE_DECISION,
    EditRecord,
    ReviewDesk,
    ReviewOutcome,
    RunAdvancer,
    Submission,
    SubmittedReview,
    review_records,
)
from .packet import (
    APPROVE_VERDICT,
    DEFAULT_VERDICTS,
    EDIT_VERDICT,
    NARROWED_VERDICTS,
    ROLES,
    SEND_BACK_VERDICT,
    Evidence,
    GateReport,
    OptionBank,
    PriorVisit,
    ReviewBlock,
    Reviewer,
    ReviewPacket,
    Seat,
    SignOff,
    build_packet,
    human_node_ids,
    pipeline_of,
    verdicts_at,
)
from .page import render, write

__all__ = [
    "APPROVE_VERDICT",
    "DEFAULT_VERDICTS",
    "EDIT_VERDICT",
    "ENGINE_DECISION",
    "NARROWED_VERDICTS",
    "REASON_HUMAN_REVIEW",
    "ROLES",
    "SEND_BACK_VERDICT",
    "EditRecord",
    "Evidence",
    "GateReport",
    "OptionBank",
    "PriorVisit",
    "ReviewBlock",
    "ReviewDesk",
    "ReviewOutcome",
    "ReviewPacket",
    "ReviewPageDelivery",
    "Reviewer",
    "RunAdvancer",
    "Seat",
    "SignOff",
    "Submission",
    "SubmittedReview",
    "build_packet",
    "human_node_ids",
    "pipeline_of",
    "render",
    "review_records",
    "verdicts_at",
    "write",
]
