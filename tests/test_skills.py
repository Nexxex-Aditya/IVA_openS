import pytest
from pathlib import Path

from iva.skills.base import Skill, SkillInput, SkillOutput, SkillTriggers, SkillExecution

class TestSkillInput:
    
    def test_required_input_missing(self):
        inp = SkillInput(name="test", type="str", required=True)
        valid, error = inp.validate(None)
        assert not valid
        assert "missing" in error.lower()
    
    def test_required_input_provided(self):
        inp = SkillInput(name="test", type="str", required=True)
        valid, error = inp.validate("hello")
        assert valid
        assert error == ""
    
    def test_optional_input_missing(self):
        inp = SkillInput(name="test", type="str", required=False, default="default")
        valid, error = inp.validate(None)
        assert valid
    
    def test_type_validation_string(self):
        inp = SkillInput(name="test", type="str")
        valid, _ = inp.validate("hello")
        assert valid
        
        valid, error = inp.validate(123)
        assert not valid
    
    def test_type_validation_int(self):
        inp = SkillInput(name="test", type="int")
        valid, _ = inp.validate(42)
        assert valid
        
        valid, error = inp.validate("not an int")
        assert not valid
    
    def test_enum_validation(self):
        inp = SkillInput(name="op", type="enum", options=["read", "write"])
        
        valid, _ = inp.validate("read")
        assert valid
        
        valid, error = inp.validate("delete")
        assert not valid
        assert "one of" in error.lower()

class TestSkillTriggers:
    
    def test_keyword_matching(self):
        triggers = SkillTriggers(keywords=["analyze", "data", "csv"])
        
        score = triggers.matches("Please analyze this data")
        assert score > 0
        
        score = triggers.matches("Hello world")
        assert score == 0
    
    def test_file_type_matching(self):
        triggers = SkillTriggers(file_types=[".csv", ".xlsx"])
        
        score = triggers.matches("Process this file", files=["data.csv"])
        assert score > 0
        
        score = triggers.matches("Process this file", files=["data.pdf"])
        assert score == 0

class TestSkill:
    
    def test_skill_creation(self):
        skill = Skill(
            name="test_skill",
            version="1.0.0",
            description="A test skill",
            triggers=SkillTriggers(keywords=["test"]),
            inputs=[SkillInput(name="input", type="str")],
            outputs=[SkillOutput(name="output", type="str")],
            execution=SkillExecution(type="python", handler="handlers.test")
        )
        
        assert skill.name == "test_skill"
        assert skill.version == "1.0.0"
    
    def test_validate_inputs(self):
        skill = Skill(
            name="test",
            version="1.0.0",
            description="Test",
            triggers=SkillTriggers(),
            inputs=[
                SkillInput(name="required_input", type="str", required=True),
                SkillInput(name="optional_input", type="int", required=False, default=10)
            ],
            outputs=[],
            execution=SkillExecution()
        )
        
        valid, errors = skill.validate_inputs({"required_input": "hello"})
        assert valid
        
        valid, errors = skill.validate_inputs({})
        assert not valid
        assert len(errors) > 0
    
    def test_to_tool_definition(self):
        skill = Skill(
            name="file_reader",
            version="1.0.0",
            description="Reads files",
            triggers=SkillTriggers(),
            inputs=[
                SkillInput(name="path", type="str", description="File path", required=True),
                SkillInput(name="encoding", type="str", required=False, default="utf-8")
            ],
            outputs=[SkillOutput(name="content", type="str")],
            execution=SkillExecution()
        )
        
        tool_def = skill.to_tool_definition()
        
        assert tool_def["type"] == "function"
        assert tool_def["function"]["name"] == "file_reader"
        assert "path" in tool_def["function"]["parameters"]["properties"]
        assert "path" in tool_def["function"]["parameters"]["required"]