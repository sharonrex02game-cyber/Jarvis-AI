# Development Progress

## Current phase

Phase 7 - Voice (pending live results)

## Completed

- Phases 0 to 6: foundation, OpenRouter, agent and permissions, computer control, browser, vision and OCR
- Phase 7: openWakeWord "Hey Jarvis", faster-whisper speech recognition, Kokoro British voice,
  voice conversation loop with follow-ups, interruption by wake word, spoken permission requests,
  models unload after 5 idle minutes

## Known limits

- Voice mode is started with /voice; running at startup comes in Phase 11
- Interruption works best with headphones (speakers can feed back into the mic)
- Spoken permission is not yet tied to identity (Phase 8)

## Next steps

- Phase 8: identity verification (voice, camera face check, PIN fallback)