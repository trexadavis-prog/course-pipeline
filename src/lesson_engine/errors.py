"""Engine-wide exception hierarchy."""


class EngineError(Exception):
    """Base class for every error raised by the engine."""


class JobFileError(EngineError):
    """The job file is unreadable, malformed, or missing required fields."""


class RegistryError(EngineError):
    """No StepDefinition matches the requested key, or the registry is malformed."""


class SentinelError(EngineError):
    """Raised when sentinel markers cannot be parsed."""


class SentinelContractError(SentinelError):
    """A stage's sentinel contract was violated (missing / duplicate / empty)."""


class SpecSourceError(EngineError):
    """A spec document could not be resolved or read."""


class LedgerError(EngineError):
    """The ledger rejected an operation."""


class RunStoreError(EngineError):
    """The run directory is missing or inconsistent."""


class GenerationError(EngineError):
    """The generator invocation failed, was not configured, or misused the harness tools."""


class EmitError(EngineError):
    """The emitter failed to deliver the lesson."""


class ConfigError(EngineError):
    """Required configuration or secret is absent."""


class RoutingError(EngineError):
    """A model-routing reason is not one of the typed reasons the engine recognises."""


class CurriculumError(JobFileError):
    """A curriculum overlay identifier, version, or hash in the job is unusable."""


class SourceBundleError(EngineError):
    """The job's source bundle could not be loaded from an approved source."""


class ReviewError(EngineError):
    """A reviewer's submission does not fit the node it was made at.

    Raised BEFORE anything is written, so a mistyped verdict, an option count
    the checkpoint does not allow, or an edit naming a block nobody produced
    is reported back to the person instead of reaching the engine as a
    half-valid decision.
    """


class LmsClientError(EngineError):
    """The LMS Course Builder API returned an error or was unreachable."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str = "lms_client_error",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class StepJobError(EngineError):
    """A Course Builder step-job request could not be accepted or found."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int = 400,
        reference: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.reference = reference
