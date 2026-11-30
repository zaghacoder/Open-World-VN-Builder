from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Severity = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A machine-readable SDK or build diagnostic."""

    severity: Severity
    code: str
    message: str
    path: str = ""
    line: int | None = None
    source: str = ""

    def format(self) -> str:
        location = self.path
        if self.line is not None:
            location = f"{location}:{self.line}" if location else f"line {self.line}"
        suffix = f" [{location}]" if location else ""
        origin = f" {self.source}" if self.source else ""
        return f"{self.severity.upper()} {self.code}{suffix}{origin}: {self.message}"

    def payload(self) -> dict[str, object]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "path": self.path,
            "line": self.line,
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class Issue:
    severity: Severity
    code: str
    message: str
    path: str = ""

    def format(self) -> str:
        location = f" [{self.path}]" if self.path else ""
        return f"{self.severity.upper()} {self.code}{location}: {self.message}"


class OWVNError(Exception):
    """Base class for expected builder failures."""


class ProjectError(OWVNError):
    """The project directory or metadata is invalid."""


class ValidationFailure(OWVNError):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        errors = [issue for issue in issues if issue.severity == "error"]
        super().__init__("\n".join(issue.format() for issue in errors) or "Validation failed")


class SDKError(OWVNError):
    """The external Ren'Py SDK is missing or incompatible."""


class CompileError(OWVNError):
    """The build could not be generated safely."""


class MigrationError(ProjectError):
    """A project or record cannot be migrated to the supported version."""
