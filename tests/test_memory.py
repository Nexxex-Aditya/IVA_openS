import pytest
import tempfile
import os
from pathlib import Path

from iva.memory.working import WorkingMemory

class TestWorkingMemory:
    
    def test_add_messages(self):
        memory = WorkingMemory()
        
        memory.add_user_message("Hello")
        memory.add_assistant_message("Hi there!")
        
        assert len(memory.messages) == 2
        assert memory.messages[0].role == "user"
        assert memory.messages[1].role == "assistant"
    
    def test_get_last_messages(self):
        memory = WorkingMemory()
        
        memory.add_user_message("First")
        memory.add_assistant_message("Response 1")
        memory.add_user_message("Second")
        memory.add_assistant_message("Response 2")
        
        assert memory.get_last_user_message() == "Second"
        assert memory.get_last_assistant_message() == "Response 2"
    
    def test_conversation_history(self):
        memory = WorkingMemory()
        
        memory.add_user_message("Hello")
        memory.add_assistant_message("Hi!")
        
        history = memory.get_conversation_history()
        
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello"
    
    def test_context(self):
        memory = WorkingMemory()
        
        memory.set_context("file", "test.csv")
        memory.set_context("count", 42)
        
        assert memory.get_context("file") == "test.csv"
        assert memory.get_context("count") == 42
        assert memory.get_context("nonexistent") is None
    
    def test_trim_messages(self):
        memory = WorkingMemory(max_turns=2)
        
        for i in range(10):
            memory.add_user_message(f"User {i}")
            memory.add_assistant_message(f"Assistant {i}")
        
        assert len(memory.messages) <= 4
    
    def test_clear(self):
        memory = WorkingMemory()
        
        memory.add_user_message("Hello")
        memory.set_context("key", "value")
        memory.store_task_result("task1", {"result": "done"})
        
        memory.clear()
        
        assert len(memory.messages) == 0
        assert len(memory.context) == 0
        assert len(memory.task_results) == 0
    
    def test_task_results(self):
        memory = WorkingMemory()
        
        memory.store_task_result("task_1", {"status": "success", "data": [1, 2, 3]})
        
        result = memory.get_task_result("task_1")
        assert result["status"] == "success"
        
        assert memory.get_task_result("nonexistent") is None