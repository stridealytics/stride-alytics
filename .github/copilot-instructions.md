<!-- mermaid-ai-skills:start -->
## Mermaid Diagrams

When the user asks to create, edit, or visualize a diagram, follow the
instructions in `.github/instructions/mermaid.instructions.md`.
<!-- mermaid-ai-skills:end -->

## Running locally

From the repository root:

- `.\dev` starts the backend (port 8000) and frontend (port 3000) on local data.
- `.\dev --test` runs every test suite.
- `.\dev --copy-prod` replaces local data with a fresh production copy. The user must run it: it
  prompts for the database URL with hidden input. Never ask for that URL or password in chat.

On macOS or Linux use `uv run --project backend python scripts/dev_local.py` in place of `.\dev`.
For setup, production data and troubleshooting, read [LOCAL-DEV-SETUP.md](../LOCAL-DEV-SETUP.md)
("One command").
