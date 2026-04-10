from __future__ import annotations

from typing import Optional

from agent.schemas import DeploymentAction, DeploymentPlan


ALLOWED_ENVS = {"dev", "qa", "staging", "prod"}


def target_env_for_plan(plan: DeploymentPlan) -> Optional[str]:
    """
    Determines which environment the plan targets (for approval/policy checks).
    """
    if plan.action == DeploymentAction.deploy:
        return plan.inputs.environment
    if plan.action == DeploymentAction.promote:
        return plan.inputs.to_env
    if plan.action == DeploymentAction.rollback:
        return plan.inputs.environment
    return None


def validate_plan(plan: DeploymentPlan) -> None:
    """
    Enforces deterministic rules regardless of what the LLM returns.
    Raises ValueError with a helpful message when invalid.
    """
    # Basic allowed env validation
    for env_field in ("environment", "from_env", "to_env"):
        v = getattr(plan.inputs, env_field, None)
        if v is not None and v not in ALLOWED_ENVS:
            raise ValueError(f"Invalid {env_field}='{v}'. Allowed: {sorted(ALLOWED_ENVS)}")

    # Required fields per action
    if plan.action == DeploymentAction.deploy:
        if not plan.inputs.environment:
            raise ValueError("Missing required field: Environment (e.g., Environment: qa)")
        if not plan.inputs.version:
            raise ValueError("Missing required field: Version (e.g., Version: 1.2.3)")

    elif plan.action == DeploymentAction.promote:
        if not plan.inputs.from_env:
            raise ValueError("Missing required field: FromEnv (e.g., FromEnv: qa)")
        if not plan.inputs.to_env:
            raise ValueError("Missing required field: ToEnv (e.g., ToEnv: prod)")
        if not plan.inputs.version:
            raise ValueError("Missing required field: Version (e.g., Version: 1.2.3)")

    elif plan.action == DeploymentAction.rollback:
        if not plan.inputs.environment:
            raise ValueError("Missing required field: Environment (e.g., Environment: prod)")
        if not plan.inputs.rollback_to:
            raise ValueError("Missing required field: RollbackTo (e.g., RollbackTo: 1.2.2)")

    # Prod governance rule: require change id
    t_env = target_env_for_plan(plan)
    if t_env == "prod":
        if not plan.inputs.change_id:
            raise ValueError("Prod requests require ChangeId (e.g., ChangeId: CHG-12345).")

    # Ensure workflow routing matches action (guardrail)
    expected_workflow = {
        DeploymentAction.deploy: "deploy-service.yml",
        DeploymentAction.promote: "promote.yml",
        DeploymentAction.rollback: "rollback.yml",
    }[plan.action]

    if plan.workflow_file != expected_workflow:
        raise ValueError(
            f"Workflow mismatch for action '{plan.action}'. "
            f"Expected workflow_file='{expected_workflow}', got '{plan.workflow_file}'."
        )