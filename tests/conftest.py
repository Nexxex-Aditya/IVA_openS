import pytest
import tempfile
import os
from pathlib import Path

@pytest.fixture(scope="session")
def temp_data_dir():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)

@pytest.fixture(autouse=True)
def setup_test_env(temp_data_dir):
    os.environ["IVA_DB_PATH"] = str(temp_data_dir / "test.db")
    os.environ["IVA_VECTOR_PATH"] = str(temp_data_dir / "vectors")
    yield

@pytest.fixture
def sample_skill_yaml():
    return """
name: test_skill
version: "1.0.0"
description: A test skill

triggers:
  keywords:
    - test
    - example

inputs:
  - name: value
    type: string
    description: Test value
    required: true

outputs:
  - name: result
    type: string
    description: Test result

execution:
  type: python
  handler: test_handler
  timeout: 30
    return """name,age,salary
Alice,30,50000
Bob,25,45000
Charlie,35,60000
Diana,28,52000