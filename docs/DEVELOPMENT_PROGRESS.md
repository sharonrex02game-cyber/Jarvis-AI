# Development Progress

## Status

Phases 0 to 9 complete and checked on the target laptop (Phase 10 dashboard skipped on purpose;
Phase 11 reduced to the items below).

## Built

- Core: lifecycle, settings, logging, module loader
- AI: OpenRouter provider, retries, model fallback with saved cooldowns, vision model
- Agent: tool registry (35 tools), permission levels 1 to 3, audit log, multi-step loop
- Computer control: applications, windows, keyboard, mouse, authorised-folder files
- Browser (Playwright), screen capture and local OCR, camera
- Voice: wake word, speech recognition, British voice, interruption, spoken permissions
- Identity: voice, face, PIN (Argon2id), session, fails closed in voice mode
- Memory: SQLite, relevant notes only sent to the AI
- Checks: 162 automated tests and scripts/live_check.py

## Known limits

- Free models share one daily limit; credit or a paid fallback is the real fix
- Voice and face matching can be fooled by recordings or photos (no liveness check)
- Biometric data is stored locally, not encrypted
- Voice mode starts with /voice (no autostart yet)

## Not done

- Dashboard (optional)
- Start at login, resource tuning and a final security review