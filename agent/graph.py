from __future__ import annotations

import json
import re
from typing import Any, Dict, TypedDict

from langgraph.graph import StateGraph, END

from agent.llm import get_llm
from agent.prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from agent.schemas import AgentResult, DeploymentPlan
from agent.policy import validate_plan
from agent.tools import dispatch_workflow


# ---------- State ----------

class AgentState(TypedDict, total=False):
    raw_text: str
    extracted_fields: Dict[str, str]
    plan: Dict[str, Any]          # raw JSON dict from LLM
    validated_plan: DeploymentPlan
    error: str
    dispatch_status_code: int
    dispatch_error: str


# ---------- Helpers ----------

_KEY_VALUE_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _-]{0,40})\s*:\s*(.+?)\s*$")


def extract_key_values(raw_text: str) -> Dict[str, str]:
    """
    Extracts Key: Value pairs from the text.
    Example: "Service: orders-api" => {"service": "orders-api"}
    Keeps original keys too in a simple normalized form.
    """
    out: Dict[str, str] = {}
    for line in raw_text.splitlines():
        m = _KEY_VALUE_RE.match(line)
        if not m:
            continue
        key = m.group(1).strip()
        value = m.group(2).strip()

        # normalize common keys to predictable names
        k_norm = key.lower().strip().replace(" ", "_").replace("-", "_")
        # Map common variants
        key_map = {
            "service": "service",
            "action": "action",
            "environment": "environment",
            "env": "environment",
            "version": "version",
            "changeid": "change_id",
            "change_id": "change_id",
            "fromenv": "from_env",
            "from_env": "from_env",
            "toenv": "to_env",
            "to_env": "to_env",
            "rollbackto": "rollback_to",
            "rollback_to": "rollback_to",
            "notes": "notes",
        }
        out[key_map.get(k_norm, k_norm)] = value

    # Light subject extraction (optional)
    for line in raw_text.splitlines():
        if line.lower().startswith("subject:"):
            out.setdefault("subject", line.split(":", 1)[1].strip())
            break

    return out


# ---------- Nodes ----------

def ingest_node(state: AgentState) -> AgentState:
    raw_text = state["raw_text"]
    extracted = extract_key_values(raw_text)
    return {**state, "extracted_fields": extracted}


def interpret_node(state: AgentState) -> AgentState:
    llm = get_llm()
    extracted = state.get("extracted_fields", {})
    prompt = USER_PROMPT_TEMPLATE.format(
        raw_text=state["raw_text"],
        extracted_fields_json=json.dumps(extracted, indent=2),
    )

    # Use system + user messages
    resp = llm.invoke(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
    )

    content = resp.content.strip()
    try:
        plan_dict = json.loads(content)
    except Exception as e:
        return {**state, "error": f"LLM did not return valid JSON. Error: {e}. Raw output: {content}"}

    return {**state, "plan": plan_dict}


def policy_node(state: AgentState) -> AgentState:
    if state.get("error"):
        return state
    try:
        validated = DeploymentPlan.model_validate(state["plan"])
        validate_plan(validated)
    except Exception as e:
        return {**state, "error": str(e)}

    return {**state, "validated_plan": validated}


def dispatch_node(state: AgentState) -> AgentState:
    if state.get("error"):
        return state

    plan: DeploymentPlan = state["validated_plan"]

    # Convert to workflow inputs expected by each workflow.
    # Keep keys aligned with workflow input names.
    if plan.action.value == "deploy":
        inputs = {
            "service": plan.inputs.service,
            "environment": plan.inputs.environment,
            "version": plan.inputs.version,
            "change_id": plan.inputs.change_id or "",
            "notes": plan.inputs.notes or "",
        }
    elif plan.action.value == "promote":
        inputs = {
            "service": plan.inputs.service,
            "from_env": plan.inputs.from_env,
            "to_env": plan.inputs.to_env,
            "version": plan.inputs.version,
            "change_id": plan.inputs.change_id or "",
            "notes": plan.inputs.notes or "",
        }
    else:  # rollback
        inputs = {
            "service": plan.inputs.service,
            "environment": plan.inputs.environment,
            "rollback_to": plan.inputs.rollback_to,
            "change_id": plan.inputs.change_id or "",
            "notes": plan.inputs.notes or "",
        }

    status, err = dispatch_workflow(plan.workflow_file, plan.ref, inputs)
    new_state: AgentState = {**state, "dispatch_status_code": status}
    if err:
        new_state["dispatch_error"] = err
    return new_state


def build_graph():
    g = StateGraph(AgentState)

    g.add_node("ingest", ingest_node)
    g.add_node("interpret", interpret_node)
    g.add_node("policy", policy_node)
    g.add_node("dispatch", dispatch_node)

    g.set_entry_point("ingest")
    g.add_edge("ingest", "interpret")
    g.add_edge("interpret", "policy")
    g.add_edge("policy", "dispatch")
    g.add_edge("dispatch", END)

    return g.compile()


def run_agent(raw_text: str) -> AgentResult:
    graph = build_graph()
    final_state = graph.invoke({"raw_text": raw_text})

    if final_state.get("error"):
        # Treat policy/parse errors as clarification-needed in MVP UX
        return AgentResult(
            ok=False,
            clarification_needed=True,
            clarification_question=final_state["error"],
            debug={
                "extracted_fields": final_state.get("extracted_fields", {}),
                "llm_plan": final_state.get("plan"),
            },
        )

    plan: DeploymentPlan = final_state["validated_plan"]
    status = final_state.get("dispatch_status_code")

    if status != 204:
        return AgentResult(
            ok=False,
            plan=plan,
            dispatch_status_code=status,
            dispatch_error=final_state.get("dispatch_error", "Unknown dispatch error"),
            debug={"extracted_fields": final_state.get("extracted_fields", {})},
        )

    return AgentResult(
        ok=True,
        plan=plan,
        dispatch_status_code=status,
        debug={"extracted_fields": final_state.get("extracted_fields", {})},
    )