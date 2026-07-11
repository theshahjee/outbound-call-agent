# Contributing

Thanks for your interest in improving this project! Contributions of all kinds
are welcome — bug reports, features, docs, and tests.

## Getting set up

1. Fork and clone the repository.
2. Copy `.env.example` to `.env` and fill in the values you need.
3. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Run the stack with `make up` (Docker) or start the API and Celery worker
   locally as described in the [README](./README.md).

## Workflow

1. Create a branch from `main`: `git checkout -b feature/short-description`.
2. Make your change in focused, logically-grouped commits.
3. Make sure the app still imports and starts cleanly and that migrations run.
4. Open a pull request against `main` and fill in the PR template.

## Conventions

- Follow the existing code style (PEP 8, type hints where practical, async I/O
  for anything that touches the network or database).
- Keep secrets out of the repository — configuration belongs in `.env`, and new
  settings should be added to `.env.example` with a safe placeholder value.
- Never commit real contact data, recordings, or transcripts.
- Write clear commit messages describing the "why", not just the "what".

## Reporting issues

When filing a bug, please include reproduction steps, the expected vs. actual
behaviour, and relevant logs (with any credentials or personal data redacted).
