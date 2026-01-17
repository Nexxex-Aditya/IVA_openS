from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Any

from iva.rules import get_rules_engine

router = APIRouter()

class ConditionInput(BaseModel):
    field: str
    operator: str
    value: Optional[Any] = None
    value2: Optional[Any] = None

class ActionInput(BaseModel):
    type: str
    params: dict = {}

class CreateRuleRequest(BaseModel):
    name: str
    description: str = ""
    conditions: list[ConditionInput]
    condition_logic: str = "AND"
    actions: list[ActionInput]
    priority: int = 0

class EvaluateRequest(BaseModel):
    data: dict

class BatchEvaluateRequest(BaseModel):
    records: list[dict]

@router.get("/rules")
async def list_rules():
    engine = get_rules_engine()
    rules = engine.list_rules()
    
    return {
        "rule_count": len(rules),
        "rules": [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "enabled": r.enabled,
                "priority": r.priority,
                "condition_count": len(r.conditions),
                "action_count": len(r.actions)
            }
            for r in rules
        ]
    }

@router.post("/rules")
async def create_rule(request: CreateRuleRequest):
    engine = get_rules_engine()
    
    rule = engine.add_rule(
        name=request.name,
        description=request.description,
        conditions=[c.model_dump() for c in request.conditions],
        condition_logic=request.condition_logic,
        actions=[a.model_dump() for a in request.actions],
        priority=request.priority
    )
    
    return {
        "success": True,
        "message": f"Rule '{rule.name}' created",
        "rule_id": rule.id
    }

@router.get("/rules/{rule_id}")
async def get_rule(rule_id: str):
    engine = get_rules_engine()
    rule = engine.get_rule(rule_id)
    
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    
    return rule.to_dict()

@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: str):
    engine = get_rules_engine()
    
    if engine.remove_rule(rule_id):
        return {"success": True, "message": "Rule deleted"}
    else:
        raise HTTPException(status_code=404, detail="Rule not found")

@router.post("/rules/evaluate")
async def evaluate_data(request: EvaluateRequest):
    engine = get_rules_engine()
    
    result = await engine.evaluate(request.data)
    
    return {
        "matched_rules": result["matched_rules"],
        "actions_executed": len(result["actions_executed"]),
        "approved": result["approved"],
        "rejected": result["rejected"],
        "escalated": result["escalated"],
        "flags": result["flags"],
        "final_data": result["data"]
    }

@router.post("/rules/evaluate-batch")
async def evaluate_batch(request: BatchEvaluateRequest):
    engine = get_rules_engine()
    
    result = await engine.validate_batch(request.records)
    
    return {
        "total": result["total"],
        "approved": result["approved"],
        "rejected": result["rejected"],
        "escalated": result["escalated"],
        "flagged": result["flagged"],
        "summary": f"{result['approved']}/{result['total']} approved"
    }

@router.post("/rules/reload")
async def reload_rules():
    engine = get_rules_engine()
    engine.load_rules()
    
    return {
        "success": True,
        "message": f"Loaded {len(engine.rules)} rules"
    }