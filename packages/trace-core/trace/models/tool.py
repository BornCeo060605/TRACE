"""Tool registration and schema models for TRACE Core."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from trace.contracts.enums import OperationType, ResourceSensitivity
from trace.exceptions import ValidationError
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema import ValidationError as JsonSchemaValidationError
from pydantic import BaseModel, Field


class ToolDefinition(BaseModel):
    """Registered tool metadata and schema enforced by the Controlled Execution Gateway."""

    tool_name: str
    description: str = ""
    category: str = "custom"
    default_operation: OperationType = OperationType.EXECUTE
    default_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    requires_approval: bool = False
    allowed_operations: list[OperationType] = Field(
        default_factory=lambda: [OperationType.READ, OperationType.SEARCH, OperationType.EXECUTE]
    )
    timeout_seconds: float = 15.0
    protected: bool = True

    def validate_arguments(self, arguments: dict[str, Any]) -> None:
        """Validate tool call arguments against the registered JSON schema."""
        try:
            validator = Draft202012Validator(self.input_schema)
            validator.validate(arguments)
        except JsonSchemaValidationError as exc:
            raise ValidationError(
                f"Invalid arguments for tool '{self.tool_name}': {exc.message}",
                details={"tool_name": self.tool_name, "schema_path": list(exc.path)},
            ) from exc


ToolCallable = Callable[[dict[str, Any]], Any] | Callable[[dict[str, Any]], Awaitable[Any]]
