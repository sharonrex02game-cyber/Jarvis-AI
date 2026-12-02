# Development Progress

## Current phase

Phase 5 - Browser automation (pending live results)

## Completed

- Phase 0 - Planning and environment
- Phase 1 - Core foundation
- Phase 2 - OpenRouter integration
- Phase 3 - Agent loop, tool registry, permissions, audit log
- Phase 4 - Applications, windows, keyboard, mouse, authorised-folder files
- Phase 5 - Playwright browser tools on a dedicated thread, own Chrome profile,
  http/https only, private addresses blocked, click and form-fill need confirmation,
  password fields refused, page text marked untrusted

## Known limits

- Page text is sent to the AI model; free models log prompts
- DNS-based access to private addresses is not checked (only literal addresses and localhost)
- Mouse clicks need confirmation until Phase 6 adds vision

## Next steps

- Phase 6: screenshots, OCR, screen understanding