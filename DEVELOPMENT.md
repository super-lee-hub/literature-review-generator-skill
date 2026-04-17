# Development Guide

> Audience: contributors and maintainers.
> This file is intentionally development-facing; end users should start from the README files instead.

This file is for contributors and local development workflows.

## Recommended Environment

The project is maintained primarily in the `literature-review-generator-skill` conda environment.

```bash
conda env create -f environment.yml
conda activate literature-review-generator-skill
pip install -r requirements-dev.txt
```

## Dependency Split

- `requirements.txt`: runtime dependencies for normal use
- `requirements-dev.txt`: development, testing, and type-checking dependencies
- `environment.yml`: recommended conda environment bootstrap

## Removed GUI E2E layer

The old Playwright-based GUI layer is no longer part of the canonical path and should not be restored for new work.

## Common Developer Commands

Run all tests:

```bash
pytest -q
```

Run type checking:

```bash
pyright
```

Canonical development now happens through repo-local skills and `runtime/**`.

## What Not To Commit

Do not commit local or generated files such as:

- `.env`
- `config.ini`
- `output/`
- `logs/`
- `tmp/`
- `venv/`
- IDE settings or cache directories

These are already covered by `.gitignore`.
