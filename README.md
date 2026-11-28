# Project Jarvis

A personal AI desktop assistant for Windows 11. Clean-room rebuild.

- AI brain: OpenRouter API (cloud). Prompts sent to it leave this computer.
- Everything else (voice, vision, tools, memory) runs locally.
- Modular: each capability is an independent module that registers tools.

## Requirements

- Windows 11, Python 3.12
- An OpenRouter API key (needed from Phase 2)

## Setup

    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env

Then edit .env and add your own values. Never commit .env.

## Run

Not available yet (Phase 1 builds the application entry point).

## Documentation

See the docs folder: ARCHITECTURE.md, DEVELOPMENT_PROGRESS.md, SECURITY.md, MODULES.md.
