from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class DeploymentAction(str, Enum):
    deploy = "deploy"
    promote = "promote"
    rollback = "rollback"


AllowedEnvironment = Literal["dev", "qa", "staging", "prod"]


class DeploymentInputs(BaseModel):
    # Common
    service: str = Field(..., min_length=1)

    # Deploy
    environment: Optional[AllowedEnvironment] = None
    version: Optional[str] = None

    # Promote
    from_env: Optional[AllowedEnvironment] = None
    to_env: Optional[AllowedEnvironment] = None

    # Rollback
    rollback_to: Optional[str] = None

    # Governance / metadata
    change_id: Optional[str] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _strip_fields(self) -> "DeploymentInputs":
        # Normalize whitespace on string-like fields
        for k, v in self.__dict__.items():
            if isinstance(v, str):
                setattr(self, k, v.strip())
        return self


class DeploymentPlan(BaseModel):
    """
    The final normalized plan produced by the agent.
    This is what you dispatch to GitHub Actions.
    """
    action: DeploymentAction
    workflow_file: str = Field(..., description="GitHub Actions workflow filename, e.g. deploy-service.yml")
    ref: str = Field(default="main", description="Git ref to run workflow on (branch or tag)")
    inputs: DeploymentInputs

    # Useful for UX/debug
    summary: str = Field(..., description="One-line summary of what will happen")
    requires_approval: bool = Field(default=False)

    @model_validator(mode="after")
    def _basic_constraints(self) -> "DeploymentPlan":
        if not self.workflow_file.endswith(".yml") and not self.workflow_file.endswith(".yaml"):
            raise ValueError("workflow_file must end with .yml or .yaml")
        return self


class AgentResult(BaseModel):
    ok: bool
    plan: Optional[DeploymentPlan] = None
    clarification_needed: bool = False
    clarification_question: Optional[str] = None
    dispatch_status_code: Optional[int] = None
    dispatch_error: Optional[str] = None
    debug: Dict[str, Any] = Field(default_factory=dict)