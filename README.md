# IVA

A local-first AI automation framework with extensible skills and workflows. Build powerful AI automations using open-source LLMs—no finetuning or cloud APIs required.

## Requirements

- Python 3.10+
- [Ollama](https://ollama.ai) installed and running

## Quick Start

### 1. Install Ollama

Download and install from [ollama.ai](https://ollama.ai)

### 2. Pull a Model

```bash
ollama pull llama3.2
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

Or install as package:

```bash
pip install -e .
```

### 4. Run the Server

```bash
python -m iva.api.main
```

The API server will start at `http://localhost:8000`

### 5. CLI Usage

```bash
python -m iva.cli chat "Hello, how are you?"
```

## API Endpoints

- `POST /api/chat` - Send a message
- `GET /api/skills` - List available skills
- `GET /api/memory/stats` - Get memory statistics
- `WS /api/ws/chat` - WebSocket for real-time chat

## Configuration

Edit `config/default.yaml` to customize:

- LLM model and settings
- Memory configuration
- API settings

## Features

- Chat with local LLMs via Ollama
- Skills system for extensibility
- Memory and context management
- Desktop automation
- Vision capabilities
- Task scheduling

## License

Apache-2.0
