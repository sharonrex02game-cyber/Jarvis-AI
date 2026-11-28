# Security

## Principles

- API keys live only in .env, which is excluded from Git.
- The PIN, biometric data and the memory database are never sent to OpenRouter.
- Only the minimum context needed for a task is sent to the cloud.
- OpenRouter is a cloud service: anything sent to it leaves this computer.
- Webpage and file content is untrusted data and cannot issue commands.
- The AI never executes arbitrary OS commands directly.

## Permission levels

- Level 1: ordinary actions, run automatically after normal checks
- Level 2: sensitive actions, need explicit confirmation
- Level 3: high-impact actions, need confirmation immediately before execution

## Authentication, data handling, threat limitations

To be filled in as the security and identity phases are built.
