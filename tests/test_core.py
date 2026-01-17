import pytest
from unittest.mock import AsyncMock, MagicMock, patch

class TestConfig:
    
    def test_default_config_loads(self):
        from iva.config import get_config
        config = get_config()
        
        assert config is not None
        assert config.llm.backend == "ollama"
        assert config.api.port == 8000
    
    def test_config_has_required_sections(self):
        from iva.config import get_config
        config = get_config()
        
        assert hasattr(config, 'llm')
        assert hasattr(config, 'memory')
        assert hasattr(config, 'skills')
        assert hasattr(config, 'brain')
        assert hasattr(config, 'api')

class TestSkillRegistry:
    
    def test_registry_singleton(self):
        from iva.skills.registry import get_registry
        
        reg1 = get_registry()
        reg2 = get_registry()
        
        assert reg1 is reg2
    
    def test_skills_load(self):
        from iva.skills.registry import get_registry
        
        registry = get_registry()
        registry.load()
        
        skills = registry.list_names()
        assert len(skills) >= 2
        assert "file_ops" in skills
        assert "data_analysis" in skills
    
    def test_skill_detail(self):
        from iva.skills.registry import get_registry
        
        registry = get_registry()
        registry.load()
        
        skill = registry.get("file_ops")
        assert skill is not None
        assert skill.name == "file_ops"
        assert len(skill.triggers.keywords) > 0

class TestSkillExecution:
    
    @pytest.mark.asyncio
    async def test_file_ops_list(self, tmp_path):
        from iva.skills.executor import SkillExecutor
        from iva.skills.registry import get_registry
        
        registry = get_registry()
        registry.load()
        
        executor = SkillExecutor()
        
        result = await executor.execute(
            "file_ops",
            "list_directory",
            {"path": str(tmp_path)}
        )
        
        assert result.success
        assert "result" in result.data
    
    @pytest.mark.asyncio
    async def test_invalid_skill_fails(self):
        from iva.skills.executor import SkillExecutor
        
        executor = SkillExecutor()
        
        result = await executor.execute(
            "nonexistent_skill",
            "some_action",
            {}
        )
        
        assert not result.success

class TestWorkingMemory:
    
    def test_add_messages(self):
        from iva.memory.working import WorkingMemory
        
        memory = WorkingMemory()
        memory.add_user_message("Hello")
        memory.add_assistant_message("Hi there!")
        
        assert len(memory.messages) == 2
        assert memory.messages[0]["role"] == "user"
        assert memory.messages[1]["role"] == "assistant"
    
    def test_max_turns_limit(self):
        from iva.memory.working import WorkingMemory
        
        memory = WorkingMemory(max_turns=2)
        
        for i in range(4):
            memory.add_user_message(f"User {i}")
            memory.add_assistant_message(f"Assistant {i}")
        
        assert len(memory.messages) <= 4
    
    def test_clear_memory(self):
        from iva.memory.working import WorkingMemory
        
        memory = WorkingMemory()
        memory.add_user_message("Test")
        memory.clear()
        
        assert len(memory.messages) == 0

class TestEpisodicMemory:
    
    @pytest.mark.asyncio
    async def test_store_task(self, tmp_path):
        from iva.memory.episodic import EpisodicMemory
        
        db_path = tmp_path / "test.db"
        memory = EpisodicMemory(db_path=str(db_path))
        
        await memory.store_task(
            session_id="test_session",
            request="Test request",
            response="Test response",
            success=True
        )
        
        history = await memory.get_recent_tasks(limit=10)
        assert len(history) == 1
        assert history[0]["request"] == "Test request"

class TestAuth:
    
    @pytest.mark.asyncio
    async def test_password_hashing(self):
        from iva.auth.manager import AuthManager
        
        auth = AuthManager()
        password = "testpassword123"
        
        hashed = auth.hash_password(password)
        assert hashed != password
        assert auth.verify_password(password, hashed)
        assert not auth.verify_password("wrongpassword", hashed)
    
    @pytest.mark.asyncio
    async def test_jwt_token(self, tmp_path):
        from iva.auth.manager import AuthManager, User
        from datetime import datetime
        
        auth = AuthManager(db_path=str(tmp_path / "auth.db"))
        
        user = User(
            id=1,
            email="test@example.com",
            name="Test User",
            is_admin=False,
            is_active=True,
            created_at=datetime.utcnow()
        )
        
        token = auth.create_token(user)
        assert token is not None
        
        data = auth.verify_token(token)
        assert data is not None
        assert data.user_id == 1
        assert data.email == "test@example.com"

class TestSecurity:
    
    def test_path_traversal_blocked(self):
        from iva.security.middleware import InputSanitizer
        
        safe, _, error = InputSanitizer.sanitize_path("../../../etc/passwd")
        assert not safe
        assert "traversal" in error.lower()
    
    def test_valid_path_allowed(self):
        from iva.security.middleware import InputSanitizer
        
        safe, path, _ = InputSanitizer.sanitize_path("data/test.txt")
        assert safe
    
    def test_rate_limiter(self):
        from iva.security.middleware import RateLimiter
        
        limiter = RateLimiter(requests_per_minute=5, burst_size=3)
        
        for i in range(3):
            allowed, _ = limiter.is_allowed("test_client")
            assert allowed
        
        for i in range(2):
            allowed, _ = limiter.is_allowed("test_client")

class TestAPI:
    
    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from iva.api.main import create_app
        
        app = create_app()
        return TestClient(app)
    
    def test_health_endpoint(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert "status" in data
        assert "llm_available" in data
    
    def test_root_endpoint(self, client):
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert data["name"] == "IVA - Brain OS"
    
    def test_skills_list(self, client):
        response = client.get("/api/skills")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 2

class TestIntegration:
    
    @pytest.mark.asyncio
    @pytest.mark.skip(reason="Requires Ollama running")
    async def test_full_chat_flow(self):
        from iva.core.brain import Brain
        
        brain = Brain()
        response = await brain.chat("What is 2 + 2?")
        
        assert response is not None
        assert len(response) > 0