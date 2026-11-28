# Architecture

## Processing pipeline

User input -> Input manager -> Wake word / speech recognition / text
-> Context manager -> OpenRouter brain -> Task planner
-> Structured tool calls -> Tool registry
-> Permission and security manager -> Local execution engine
-> Computer / files / browser / vision / other modules
-> Result validation -> AI response -> Text or voice output

The AI decides what should happen. The local engine decides whether it is
permitted and executes it safely. The AI never runs arbitrary OS commands.

## Decisions (approved)

- Language: Python 3.12
- Core: asyncio, one agent process; heavy workers load on demand
- Wake-word listener stays lightweight; the UI is a separate optional process
- AI provider: OpenRouter behind a provider interface (providers/base_provider.py)
- Memory: SQLite, independent of the AI provider
- No large agent frameworks; dependencies added one phase at a time

## Module relationships

Modules register tools in a central tool registry. New modules must not
require changes to the core agent.

## Data flow and provider interfaces

To be filled in as Phases 1 to 3 are built.
