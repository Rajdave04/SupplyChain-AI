from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Risk = Literal["High Risk", "Moderate Risk", "Low Risk"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Filters(Input):
    start: date | None = None
    end: date | None = None
    risk: Risk | None = None
    record_ids: list[int] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def valid_range(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("Reversed dates")
        if any(x <= 0 for x in self.record_ids):
            raise ValueError("Invalid observation ID")
        return self

    def where(self):
        terms, args = [], {}
        for key, condition in (
            ("start", "timestamp >= :start"),
            ("end", "timestamp < CAST(:end AS date) + interval '1 day'"),
            ("risk", "risk_classification = :risk"),
            ("record_ids", "record_id = ANY(:record_ids)"),
        ):
            value = getattr(self, key)
            if value:
                args[key] = value
                terms.append(condition)
        return (" WHERE " + " AND ".join(terms) if terms else ""), args


class ChatInput(Input):
    message: str = Field(min_length=1, max_length=4000)
    session_id: UUID | None = None
    allow_report: bool = False


class ReportInput(Input):
    session_id: UUID
    title: str = Field(min_length=1, max_length=120)
    evidence_refs: list[str] = Field(min_length=1, max_length=10)
    scope: str = Field(default="Selected conversation evidence", max_length=300)


class Identity(BaseModel):
    id: UUID
    role: Literal["admin", "analyst"]


class ToolResult(BaseModel):
    status: Literal["ok", "empty", "error"]
    data: dict
    evidence: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
