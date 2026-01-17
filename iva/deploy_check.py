import asyncio
import sys
from typing import NamedTuple

class CheckResult(NamedTuple):
    name: str
    passed: bool
    message: str
    critical: bool = True

async def check_ollama() -> CheckResult:
    try:
        from iva.llm.registry import get_llm
        llm = get_llm()
        available = await llm.is_available()
        
        if not available:
            return CheckResult(
                "Ollama Connection",
                False,
                "Ollama is not running. Start with: ollama serve",
                critical=True
            )
        
        models = await llm.list_models()
        if not models:
            return CheckResult(
                "Ollama Models",
                False,
                "No models found. Install with: ollama pull qwen2.5:1.5b",
                critical=True
            )
        
        return CheckResult(
            "Ollama",
            True,
            f"Connected with {len(models)} model(s)"
        )
    except Exception as e:
        return CheckResult("Ollama", False, str(e), critical=True)

def check_skills() -> CheckResult:
    try:
        from iva.skills.registry import get_registry
        registry = get_registry()
        registry.load()
        
        skills = registry.list_names()
        if not skills:
            return CheckResult(
                "Skills",
                False,
                "No skills loaded. Check iva/skills/builtin/",
                critical=True
            )
        
        return CheckResult("Skills", True, f"{len(skills)} skill(s) loaded")
    except Exception as e:
        return CheckResult("Skills", False, str(e), critical=True)

def check_database() -> CheckResult:
    try:
        from iva.config import get_config
        from pathlib import Path
        
        config = get_config()
        db_path = Path(config.memory.db_path)
        db_dir = db_path.parent
        
        if not db_dir.exists():
            db_dir.mkdir(parents=True, exist_ok=True)
        
        test_file = db_dir / ".write_test"
        test_file.write_text("test")
        test_file.unlink()
        
        return CheckResult("Database", True, f"Writable at {db_dir}")
    except Exception as e:
        return CheckResult("Database", False, str(e), critical=True)

def check_config() -> CheckResult:
    try:
        from iva.config import get_config
        config = get_config()
        
        return CheckResult("Config", True, f"Loaded (model: {config.llm.model})")
    except Exception as e:
        return CheckResult("Config", False, str(e), critical=True)

def check_api() -> CheckResult:
    try:
        from iva.api.main import create_app
        app = create_app()
        
        return CheckResult("API", True, "FastAPI app created successfully")
    except Exception as e:
        return CheckResult("API", False, str(e), critical=True)

def check_dependencies() -> CheckResult:
    missing = []
    
    deps = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("pydantic", "Pydantic"),
        ("httpx", "HTTPX"),
        ("yaml", "PyYAML"),
    ]
    
    for module, name in deps:
        try:
            __import__(module)
        except ImportError:
            missing.append(name)
    
    if missing:
        return CheckResult(
            "Dependencies",
            False,
            f"Missing: {', '.join(missing)}. Run: pip install -r requirements.txt",
            critical=True
        )
    
    return CheckResult("Dependencies", True, "All critical dependencies installed")

async def run_all_checks():
    print("\n" + "=" * 60)
    print("🧠 IVA - Deployment Readiness Check")
    print("=" * 60 + "\n")
    
    results = []
    
    results.append(check_config())
    results.append(check_dependencies())
    results.append(check_skills())
    results.append(check_database())
    results.append(check_api())
    
    results.append(await check_ollama())
    
    passed = 0
    failed = 0
    critical_failed = 0
    
    for result in results:
        status = "✅" if result.passed else "❌"
        print(f"{status} {result.name}: {result.message}")
        
        if result.passed:
            passed += 1
        else:
            failed += 1
            if result.critical:
                critical_failed += 1
    
    print("\n" + "-" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    
    if critical_failed > 0:
        print("\n⚠️  CRITICAL ISSUES FOUND")
        print("   Fix the above issues before hosting for users.")
        print("\n   Quick fixes:")
        print("   1. Start Ollama: ollama serve")
        print("   2. Pull a model: ollama pull qwen2.5:1.5b")
        print("   3. Install deps: pip install -r requirements.txt")
        return False
    else:
        print("\n🎉 ALL CHECKS PASSED!")
        print("   Your IVA instance is ready for users.")
        print("\n   Start the server with:")
        print("   python -m uvicorn iva.api.main:app --host 0.0.0.0 --port 8000")
        return True

def main():
    success = asyncio.run(run_all_checks())
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()