from __future__ import annotations

import asyncio
import sys

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

console = Console()

async def interactive_chat():
    from iva.core.brain import Brain
    from iva.llm.registry import get_llm
    
    console.print(Panel.fit(
        "[bold blue]IVA - Brain OS for Local LLMs[/bold blue]\n"
        "Type your message and press Enter. Type 'exit' to quit.",
        title="Welcome"
    ))
    
    llm = get_llm()
    if not await llm.is_available():
        console.print("[red]Warning: LLM not available. Make sure Ollama is running.[/red]")
        console.print("Run: [cyan]ollama serve[/cyan]")
        return
    
    brain = Brain()
    console.print(f"[dim]Session: {brain.session_id}[/dim]\n")
    
    while True:
        try:
            user_input = console.input("[bold green]You:[/bold green] ")
            
            if user_input.lower() in ["exit", "quit", "q"]:
                console.print("[dim]Goodbye![/dim]")
                break
            
            if not user_input.strip():
                continue
            
            with console.status("[bold blue]Thinking...[/bold blue]"):
                response = await brain.process(user_input)
            
            console.print("[bold blue]IVA:[/bold blue]", end=" ")
            
            try:
                console.print(Markdown(response.content))
            except Exception:
                console.print(response.content)
            
            if response.metadata and response.metadata.get("skills_used"):
                skills = response.metadata["skills_used"]
                console.print(f"[dim]Skills used: {', '.join(skills)}[/dim]")
            
            console.print()
        
        except KeyboardInterrupt:
            console.print("\n[dim]Interrupted. Type 'exit' to quit.[/dim]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

def main():
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "serve":
            from iva.api.main import run_server
            run_server()
        
        elif command == "chat":
            asyncio.run(interactive_chat())
        
        elif command == "skills":
            from iva.skills.registry import get_registry
            registry = get_registry()
            registry.load()
            
            console.print("[bold]Available Skills:[/bold]\n")
            for skill in registry.list_all():
                console.print(f"  [cyan]{skill.name}[/cyan] v{skill.version}")
                console.print(f"    {skill.description}")
                console.print()
        
        elif command == "version":
            from iva import __version__
            console.print(f"IVA v{__version__}")
        
        else:
            console.print(f"[red]Unknown command: {command}[/red]")
            show_help()
    else:
        asyncio.run(interactive_chat())

def show_help():
    console.print("""
[bold]IVA - Brain OS for Local LLMs[/bold]

Usage: iva [command]

Commands:
  chat     Start interactive chat (default)
  serve    Run the API server
  skills   List available skills
  version  Show version

Examples:
  iva
  iva serve
  iva skills