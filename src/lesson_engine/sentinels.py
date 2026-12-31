"""Typed sentinel blocks: the only hand-off currency between stages.

Marker convention (explicit and named -- never markdown structure, never position)::

    <<<LESSON_SENTINEL name="lesson_outline" type="outline" durable_block_id="ob-1">>>
    ...payload...
    <<<END_LESSON_SENTINEL name="lesson_outline">>>

Rules enforced here:
  * a block is identified by its declared ``name``, never by its ordinal position
  * the close tag must repeat the name, so truncated / interleaved output is caught
  * two blocks sharing a name is always an error (the reference would be ambiguous)
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from .errors import SentinelContractError, SentinelError

OPEN_TAG = "<<<LESSON_SENTINEL"
CLOSE_TAG = "<<<END_LESSON_SENTINEL"

_ATTR_RE = re.compile(r'(?P<key>[a-z_]+)\s*=\s*"(?P<value>[^"]*)"')
_TAG_RE = re.compile(r"<<<(?P<kind>END_LESSON_SENTINEL|LESSON_SENTINEL)\s+(?P<attrs>[^>]*?)>>>")


@dataclass(frozen=True)
class ApprovalStamp:
    """Proof that a human approved this block at a named checkpoint.

    A block without a stamp is AI output nobody has looked at. The engine
    stamps every block a checkpoint covers when the reviewer approves, and a
    stage whose inputs include an unstamped block is refused before any model
    call: unreviewed content never flows downstream.
    """

    approved_at: str
    approved_by: str
    checkpoint: str

    def to_dict(self) -> dict[str, str]:
        return {
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
            "checkpoint": self.checkpoint,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ApprovalStamp:
        try:
            return cls(
                approved_at=str(data["approved_at"]),
                approved_by=str(data["approved_by"]),
                checkpoint=str(data["checkpoint"]),
            )
        except (KeyError, TypeError) as exc:
            raise SentinelError(f"approval stamp is missing a field: {exc}") from exc


@dataclass(frozen=True)
class SentinelBlock:
    """One typed, named block of stage output."""

    name: str
    type: str
    payload: str
    durable_block_id: str | None = None
    #: Set by the engine when a human approved the block; never by an agent.
    approval: ApprovalStamp | None = None

    @property
    def is_approved(self) -> bool:
        return self.approval is not None

    def stamped(self, approval: ApprovalStamp) -> SentinelBlock:
        """A copy of this block carrying ``approval``."""
        return SentinelBlock(
            name=self.name,
            type=self.type,
            payload=self.payload,
            durable_block_id=self.durable_block_id,
            approval=approval,
        )

    @property
    def is_empty(self) -> bool:
        return not self.payload.strip()

    def as_json(self) -> Any:
        """Decode the payload as JSON. Only meaningful for json-typed blocks."""
        try:
            return json.loads(self.payload)
        except json.JSONDecodeError as exc:  # pragma: no cover - defensive
            raise SentinelError(f"sentinel {self.name!r} payload is not valid JSON: {exc}") from exc

    def lines(self) -> list[str]:
        return [line.strip() for line in self.payload.strip().splitlines() if line.strip()]

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "payload": self.payload,
            "durable_block_id": self.durable_block_id,
        }
        if self.approval is not None:
            data["approval"] = self.approval.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SentinelBlock:
        approval = data.get("approval")
        return cls(
            name=data["name"],
            type=data.get("type", "text"),
            payload=data.get("payload", ""),
            durable_block_id=data.get("durable_block_id"),
            approval=ApprovalStamp.from_dict(approval) if approval else None,
        )


@dataclass(frozen=True)
class SentinelSpec:
    """One entry in a stage's input or output contract."""

    name: str
    type: str = "text"
    required: bool = True
    allow_empty: bool = False
    durable: bool = False
    description: str = ""
    #: when set, this sentinel's lines become ledger commitments of this type
    commitment_type: str | None = None
    #: phases in which this sentinel may be absent without violating a required contract
    optional_in_phases: tuple[str, ...] = ()

    def required_for_phase(self, phase: str | None = None) -> bool:
        if not self.required:
            return False
        return not (phase is not None and str(phase) in self.optional_in_phases)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SentinelSpec:
        unknown = set(data) - {
            "name",
            "type",
            "required",
            "allow_empty",
            "durable",
            "description",
            "commitment_type",
            "optional_in_phases",
        }
        if unknown:
            raise SentinelError(
                f"unknown sentinel spec keys for {data.get('name')!r}: {sorted(unknown)}"
            )
        raw_optional = data.get("optional_in_phases")
        optional_in_phases: tuple[str, ...] = ()
        if raw_optional is not None:
            if isinstance(raw_optional, (str, bytes)) or not isinstance(raw_optional, Iterable):
                raise SentinelError(
                    f"sentinel {data.get('name')!r}: `optional_in_phases` must be a list of phase strings"
                )
            parsed = tuple(str(item).strip() for item in raw_optional)
            if any(not p for p in parsed):
                raise SentinelError(
                    f"sentinel {data.get('name')!r}: `optional_in_phases` holds an empty phase string"
                )
            optional_in_phases = parsed
        return cls(
            name=data["name"],
            type=data.get("type", "text"),
            required=bool(data.get("required", True)),
            allow_empty=bool(data.get("allow_empty", False)),
            durable=bool(data.get("durable", False)),
            description=data.get("description", ""),
            commitment_type=data.get("commitment_type"),
            optional_in_phases=optional_in_phases,
        )


@dataclass(frozen=True)
class ContractViolation:
    """A non-raising description of a contract problem, for gates to report."""

    code: str
    sentinel: str
    message: str


@dataclass(frozen=True)
class SentinelContract:
    """A declared set of sentinels a stage consumes or produces."""

    specs: tuple[SentinelSpec, ...] = field(default_factory=tuple)

    @classmethod
    def from_list(cls, items: Iterable[Mapping[str, Any]] | None) -> SentinelContract:
        specs = tuple(SentinelSpec.from_dict(item) for item in (items or []))
        names = [spec.name for spec in specs]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise SentinelError(f"contract declares duplicate sentinel names: {dupes}")
        return cls(specs=specs)

    def __iter__(self) -> Iterator[SentinelSpec]:
        return iter(self.specs)

    def __len__(self) -> int:
        return len(self.specs)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(spec.name for spec in self.specs)

    @property
    def required_names(self) -> tuple[str, ...]:
        return tuple(spec.name for spec in self.specs if spec.required)

    def required_names_for_phase(self, phase: str | None = None) -> tuple[str, ...]:
        return tuple(spec.name for spec in self.specs if spec.required_for_phase(phase))

    def spec_for(self, name: str) -> SentinelSpec | None:
        for spec in self.specs:
            if spec.name == name:
                return spec
        return None

    def check(
        self, blocks: Mapping[str, SentinelBlock], *, phase: str | None = None
    ) -> list[ContractViolation]:
        """Report contract problems without raising, so a gate can repair them."""
        violations: list[ContractViolation] = []
        for spec in self.specs:
            block = blocks.get(spec.name)
            if block is None:
                if spec.required_for_phase(phase):
                    violations.append(
                        ContractViolation(
                            code="missing_sentinel",
                            sentinel=spec.name,
                            message=f"required sentinel {spec.name!r} is absent from the output",
                        )
                    )
                continue
            if block.is_empty and not spec.allow_empty:
                violations.append(
                    ContractViolation(
                        code="empty_sentinel",
                        sentinel=spec.name,
                        message=f"sentinel {spec.name!r} is present but empty",
                    )
                )
            if block.type != spec.type:
                violations.append(
                    ContractViolation(
                        code="wrong_type",
                        sentinel=spec.name,
                        message=(
                            f"sentinel {spec.name!r} declared type {block.type!r}, "
                            f"contract expects {spec.type!r}"
                        ),
                    )
                )
            if spec.durable and not block.durable_block_id:
                violations.append(
                    ContractViolation(
                        code="missing_durable_block_id",
                        sentinel=spec.name,
                        message=f"sentinel {spec.name!r} must carry a durable_block_id",
                    )
                )
        return violations

    def extract(
        self, blocks: Mapping[str, SentinelBlock], *, phase: str | None = None
    ) -> dict[str, SentinelBlock]:
        """Return the contract's sentinels by NAME, raising on any violation."""
        violations = self.check(blocks, phase=phase)
        if violations:
            detail = "; ".join(f"[{v.code}] {v.message}" for v in violations)
            raise SentinelContractError(detail)
        return {spec.name: blocks[spec.name] for spec in self.specs if spec.name in blocks}


def _parse_attrs(raw: str) -> dict[str, str]:
    attrs = {m.group("key"): m.group("value") for m in _ATTR_RE.finditer(raw)}
    if "name" not in attrs:
        raise SentinelError(f"sentinel tag is missing a name attribute: {raw.strip()!r}")
    return attrs


def parse_sentinel_blocks(raw_output: str) -> dict[str, SentinelBlock]:
    """Parse raw stage output into a typed map keyed by sentinel name.

    Raises :class:`SentinelError` for malformed, unclosed, mismatched, or duplicated
    blocks. Text outside sentinel markers is ignored by design -- prose commentary
    from the model must never become a hand-off.
    """
    if raw_output is None:
        raise SentinelError("stage produced no output to parse")

    blocks: dict[str, SentinelBlock] = {}
    open_attrs: dict[str, str] | None = None
    open_at: int = 0

    for match in _TAG_RE.finditer(raw_output):
        attrs = _parse_attrs(match.group("attrs"))
        if match.group("kind") == "LESSON_SENTINEL":
            if open_attrs is not None:
                raise SentinelError(
                    f"sentinel {open_attrs['name']!r} was never closed before "
                    f"{attrs['name']!r} opened"
                )
            open_attrs, open_at = attrs, match.end()
        else:
            if open_attrs is None:
                raise SentinelError(f"close tag for {attrs['name']!r} has no matching open tag")
            if attrs["name"] != open_attrs["name"]:
                raise SentinelError(
                    f"close tag {attrs['name']!r} does not match open tag {open_attrs['name']!r}"
                )
            name = open_attrs["name"]
            if name in blocks:
                raise SentinelError(
                    f"duplicate sentinel {name!r}: extraction is by name, so duplicates "
                    "are ambiguous"
                )
            blocks[name] = SentinelBlock(
                name=name,
                type=open_attrs.get("type", "text"),
                payload=raw_output[open_at : match.start()].strip("\n"),
                durable_block_id=open_attrs.get("durable_block_id") or None,
            )
            open_attrs = None

    if open_attrs is not None:
        raise SentinelError(f"sentinel {open_attrs['name']!r} is not closed")
    return blocks


def parse_with_contract(raw_output: str, contract: SentinelContract) -> dict[str, SentinelBlock]:
    """Parse then enforce the contract. Raises on missing or duplicate required blocks."""
    return contract.extract(parse_sentinel_blocks(raw_output))


def render_sentinel_block(block: SentinelBlock) -> str:
    """Serialise a block back into the marker convention."""
    attrs = f'name="{block.name}" type="{block.type}"'
    if block.durable_block_id:
        attrs += f' durable_block_id="{block.durable_block_id}"'
    return f'{OPEN_TAG} {attrs}>>>\n{block.payload}\n{CLOSE_TAG} name="{block.name}">>>'


def render_sentinel_blocks(blocks: Iterable[SentinelBlock]) -> str:
    return "\n\n".join(render_sentinel_block(block) for block in blocks)


def _block_span_re(name: str) -> re.Pattern[str]:
    escaped = re.escape(name)
    return re.compile(
        r"<<<LESSON_SENTINEL\s+[^>]*name=\"" + escaped + r"\"[^>]*>>>"
        r".*?"
        r"<<<END_LESSON_SENTINEL\s+name=\"" + escaped + r"\"\s*>>>",
        re.DOTALL,
    )


def splice_block(raw: str, block: SentinelBlock) -> tuple[str, str]:
    """Replace a named block in place, or append it if absent.

    Returns ``(new_raw, action)`` where action is ``"replaced"`` or ``"appended"``.
    The repair rung uses this to put one repaired block back into the artifact
    without touching its neighbours.
    """
    rendered = render_sentinel_block(block)
    pattern = _block_span_re(block.name)
    if pattern.search(raw):
        return pattern.sub(lambda _: rendered, raw, count=1), "replaced"
    separator = "" if raw.endswith("\n\n") else ("\n" if raw.endswith("\n") else "\n\n")
    return raw + separator + rendered + "\n", "appended"


def blocks_to_dict(blocks: Mapping[str, SentinelBlock]) -> dict[str, Any]:
    return {name: block.to_dict() for name, block in blocks.items()}


def blocks_from_dict(data: Mapping[str, Any]) -> dict[str, SentinelBlock]:
    return {name: SentinelBlock.from_dict(value) for name, value in data.items()}
