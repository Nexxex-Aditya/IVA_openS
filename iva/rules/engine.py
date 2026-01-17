from __future__ import annotations

import json
import logging
import operator
import os
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

import yaml

logger = logging.getLogger(__name__)

class ConditionOperator(str, Enum):
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    GREATER_EQUAL = "greater_equal"
    LESS_EQUAL = "less_equal"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    MATCHES_REGEX = "matches_regex"
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"
    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"
    IN_LIST = "in_list"
    NOT_IN_LIST = "not_in_list"
    BETWEEN = "between"

class ActionType(str, Enum):
    SET_FIELD = "set_field"
    FLAG = "flag"
    SEND_NOTIFICATION = "send_notification"
    EXECUTE_SKILL = "execute_skill"
    LOG = "log"
    REJECT = "reject"
    APPROVE = "approve"
    ESCALATE = "escalate"
    TRANSFORM = "transform"

@dataclass
class Condition:
    field: str
    operator: ConditionOperator
    value: Any = None
    value2: Any = None
    
    def evaluate(self, data: dict) -> bool:
        field_value = self._get_field_value(data, self.field)
        
        op = self.operator
        
        if op == ConditionOperator.IS_NULL:
            return field_value is None
        if op == ConditionOperator.IS_NOT_NULL:
            return field_value is not None
        if op == ConditionOperator.IS_EMPTY:
            return not field_value or (isinstance(field_value, (str, list, dict)) and len(field_value) == 0)
        if op == ConditionOperator.IS_NOT_EMPTY:
            return field_value and (not isinstance(field_value, (str, list, dict)) or len(field_value) > 0)
        
        try:
            if op == ConditionOperator.EQUALS:
                return field_value == self.value
            if op == ConditionOperator.NOT_EQUALS:
                return field_value != self.value
            if op == ConditionOperator.GREATER_THAN:
                return float(field_value) > float(self.value)
            if op == ConditionOperator.LESS_THAN:
                return float(field_value) < float(self.value)
            if op == ConditionOperator.GREATER_EQUAL:
                return float(field_value) >= float(self.value)
            if op == ConditionOperator.LESS_EQUAL:
                return float(field_value) <= float(self.value)
            if op == ConditionOperator.BETWEEN:
                return float(self.value) <= float(field_value) <= float(self.value2)
        except (TypeError, ValueError):
            return False
        
        if op == ConditionOperator.CONTAINS:
            return str(self.value) in str(field_value)
        if op == ConditionOperator.NOT_CONTAINS:
            return str(self.value) not in str(field_value)
        if op == ConditionOperator.STARTS_WITH:
            return str(field_value).startswith(str(self.value))
        if op == ConditionOperator.ENDS_WITH:
            return str(field_value).endswith(str(self.value))
        if op == ConditionOperator.MATCHES_REGEX:
            return bool(re.match(self.value, str(field_value)))
        
        if op == ConditionOperator.IN_LIST:
            return field_value in self.value
        if op == ConditionOperator.NOT_IN_LIST:
            return field_value not in self.value
        
        return False
    
    def _get_field_value(self, data: dict, field: str) -> Any:
        parts = field.split(".")
        value = data
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            elif isinstance(value, list) and part.isdigit():
                idx = int(part)
                value = value[idx] if idx < len(value) else None
            else:
                return None
        return value

@dataclass
class Action:
    type: ActionType
    params: dict = field(default_factory=dict)
    
    async def execute(self, data: dict, context: dict = None) -> dict:
        result = {"success": True, "action": self.type.value}
        
        if self.type == ActionType.SET_FIELD:
            field = self.params.get("field")
            value = self.params.get("value")
            if field:
                data[field] = value
                result["message"] = f"Set {field} = {value}"
        
        elif self.type == ActionType.FLAG:
            flag_name = self.params.get("flag", "flagged")
            data[f"__{flag_name}"] = True
            result["message"] = f"Flagged as {flag_name}"
        
        elif self.type == ActionType.LOG:
            message = self.params.get("message", "Rule triggered")
            level = self.params.get("level", "INFO")
            logger.log(getattr(logging, level, logging.INFO), message)
            result["message"] = f"Logged: {message}"
        
        elif self.type == ActionType.REJECT:
            data["__rejected"] = True
            data["__rejection_reason"] = self.params.get("reason", "Rule violation")
            result["message"] = "Rejected"
        
        elif self.type == ActionType.APPROVE:
            data["__approved"] = True
            result["message"] = "Approved"
        
        elif self.type == ActionType.ESCALATE:
            data["__escalated"] = True
            data["__escalation_reason"] = self.params.get("reason", "Needs review")
            result["message"] = "Escalated for review"
        
        elif self.type == ActionType.TRANSFORM:
            field = self.params.get("field")
            transform = self.params.get("transform")
            if field and transform:
                value = data.get(field)
                if transform == "uppercase":
                    data[field] = str(value).upper()
                elif transform == "lowercase":
                    data[field] = str(value).lower()
                elif transform == "trim":
                    data[field] = str(value).strip()
                elif transform == "round":
                    data[field] = round(float(value), self.params.get("decimals", 2))
                result["message"] = f"Transformed {field}"
        
        elif self.type == ActionType.EXECUTE_SKILL:
            skill_name = self.params.get("skill")
            skill_action = self.params.get("action")
            skill_inputs = self.params.get("inputs", {})
            
            if skill_name and skill_action:
                from iva.skills.executor import SkillExecutor
                executor = SkillExecutor()
                skill_result = await executor.execute(skill_name, skill_action, skill_inputs)
                result["skill_result"] = skill_result.data
                result["message"] = f"Executed {skill_name}.{skill_action}"
        
        return result

@dataclass
class Rule:
    id: str
    name: str
    description: str = ""
    enabled: bool = True
    priority: int = 0
    conditions: list[Condition] = field(default_factory=list)
    condition_logic: str = "AND"
    actions: list[Action] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    
    def evaluate(self, data: dict) -> bool:
        if not self.enabled:
            return False
        
        if not self.conditions:
            return True
        
        results = [c.evaluate(data) for c in self.conditions]
        
        if self.condition_logic == "AND":
            return all(results)
        else:
            return any(results)
    
    async def execute_actions(self, data: dict, context: dict = None) -> list[dict]:
        results = []
        for action in self.actions:
            result = await action.execute(data, context)
            result["rule_id"] = self.id
            result["rule_name"] = self.name
            results.append(result)
        return results
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "priority": self.priority,
            "conditions": [
                {"field": c.field, "operator": c.operator.value, "value": c.value, "value2": c.value2}
                for c in self.conditions
            ],
            "condition_logic": self.condition_logic,
            "actions": [
                {"type": a.type.value, "params": a.params}
                for a in self.actions
            ],
            "created_at": self.created_at
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Rule":
        conditions = [
            Condition(
                field=c["field"],
                operator=ConditionOperator(c["operator"]),
                value=c.get("value"),
                value2=c.get("value2")
            )
            for c in data.get("conditions", [])
        ]
        
        actions = [
            Action(
                type=ActionType(a["type"]),
                params=a.get("params", {})
            )
            for a in data.get("actions", [])
        ]
        
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            enabled=data.get("enabled", True),
            priority=data.get("priority", 0),
            conditions=conditions,
            condition_logic=data.get("condition_logic", "AND"),
            actions=actions,
            created_at=data.get("created_at", datetime.utcnow().isoformat())
        )

class RulesEngine:
    
    def __init__(self, rules_dir: str = "./data/rules"):
        self.rules_dir = rules_dir
        self.rules: dict[str, Rule] = {}
        
        os.makedirs(rules_dir, exist_ok=True)
    
    def load_rules(self):
        if not os.path.exists(self.rules_dir):
            return
        
        for filename in os.listdir(self.rules_dir):
            if filename.endswith((".yaml", ".yml", ".json")):
                filepath = os.path.join(self.rules_dir, filename)
                try:
                    with open(filepath, "r") as f:
                        if filename.endswith(".json"):
                            data = json.load(f)
                        else:
                            data = yaml.safe_load(f)
                    
                    if isinstance(data, list):
                        for rule_data in data:
                            rule = Rule.from_dict(rule_data)
                            self.rules[rule.id] = rule
                    else:
                        rule = Rule.from_dict(data)
                        self.rules[rule.id] = rule
                        
                except Exception as e:
                    logger.error(f"Failed to load rule {filename}: {e}")
        
        logger.info(f"Loaded {len(self.rules)} rules")
    
    def save_rule(self, rule: Rule):
        filepath = os.path.join(self.rules_dir, f"{rule.id}.yaml")
        with open(filepath, "w") as f:
            yaml.dump(rule.to_dict(), f, default_flow_style=False)
    
    def add_rule(
        self,
        name: str,
        conditions: list[dict],
        actions: list[dict],
        description: str = "",
        condition_logic: str = "AND",
        priority: int = 0
    ) -> Rule:
        import uuid
        
        rule_id = str(uuid.uuid4())[:8]
        
        parsed_conditions = [
            Condition(
                field=c["field"],
                operator=ConditionOperator(c["operator"]),
                value=c.get("value"),
                value2=c.get("value2")
            )
            for c in conditions
        ]
        
        parsed_actions = [
            Action(
                type=ActionType(a["type"]),
                params=a.get("params", {})
            )
            for a in actions
        ]
        
        rule = Rule(
            id=rule_id,
            name=name,
            description=description,
            conditions=parsed_conditions,
            condition_logic=condition_logic,
            actions=parsed_actions,
            priority=priority
        )
        
        self.rules[rule_id] = rule
        self.save_rule(rule)
        
        return rule
    
    def get_rule(self, rule_id: str) -> Optional[Rule]:
        return self.rules.get(rule_id)
    
    def list_rules(self) -> list[Rule]:
        return sorted(self.rules.values(), key=lambda r: r.priority, reverse=True)
    
    def remove_rule(self, rule_id: str) -> bool:
        if rule_id in self.rules:
            del self.rules[rule_id]
            filepath = os.path.join(self.rules_dir, f"{rule_id}.yaml")
            if os.path.exists(filepath):
                os.remove(filepath)
            return True
        return False
    
    async def evaluate(self, data: dict, context: dict = None) -> dict:
        results = {
            "data": data.copy(),
            "matched_rules": [],
            "actions_executed": [],
            "approved": False,
            "rejected": False,
            "escalated": False,
            "flags": []
        }
        
        sorted_rules = sorted(self.rules.values(), key=lambda r: r.priority, reverse=True)
        
        for rule in sorted_rules:
            if rule.evaluate(data):
                results["matched_rules"].append(rule.name)
                
                action_results = await rule.execute_actions(data, context)
                results["actions_executed"].extend(action_results)
                
                results["data"] = data
        
        results["approved"] = data.get("__approved", False)
        results["rejected"] = data.get("__rejected", False)
        results["escalated"] = data.get("__escalated", False)
        
        for key in data:
            if key.startswith("__") and key != "__approved" and key != "__rejected" and key != "__escalated":
                if data[key] is True:
                    results["flags"].append(key[2:])
        
        return results
    
    async def validate_batch(self, records: list[dict]) -> dict:
        results = {
            "total": len(records),
            "approved": 0,
            "rejected": 0,
            "escalated": 0,
            "flagged": 0,
            "records": []
        }
        
        for record in records:
            eval_result = await self.evaluate(record.copy())
            results["records"].append(eval_result)
            
            if eval_result["approved"]:
                results["approved"] += 1
            if eval_result["rejected"]:
                results["rejected"] += 1
            if eval_result["escalated"]:
                results["escalated"] += 1
            if eval_result["flags"]:
                results["flagged"] += 1
        
        return results

_engine: Optional[RulesEngine] = None

def get_rules_engine() -> RulesEngine:
    global _engine
    if _engine is None:
        _engine = RulesEngine()
        _engine.load_rules()
    return _engine