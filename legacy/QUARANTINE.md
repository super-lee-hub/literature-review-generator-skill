# Legacy Quarantine

These surfaces are no longer canonical for execution.

## Canonical path

- `.codex/skills/literature-review-orchestrator/SKILL.md`
- `runtime/**`

## Compatibility-only modules

- `main.py`
- `ai_interface.py`
- `setup_wizard.py`
- `services/configuration_service.py`
- `services/environment_service.py`
- `services/job_runner.py`

## Removed human-first wrappers

- `services/workflow_facade.py`
- `launch_gui.py`
- `start_gui.bat`
- `start_gui_dev.bat`
- GUI-only regression tests and queue-copy checks

## Rule

If a new feature is for the canonical AI-operated path, implement it in repo-local
skills and `runtime/**`, not in quarantined compatibility modules.
