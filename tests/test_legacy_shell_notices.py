from __future__ import annotations

from types import SimpleNamespace

import main
import setup_wizard
from services.job_runner import JobRunRequest, JobRunner


def test_main_dispatch_command_prints_legacy_notice(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        main,
        "detect_runtime_environment",
        lambda: SimpleNamespace(display_name="test", needs_isolation_recommendation=False),
    )
    monkeypatch.setattr(
        "services.job_runner.build_job_request_from_args",
        lambda args: SimpleNamespace(action="analyze", progress_tracker=getattr(args, "_progress_tracker", None)),
    )

    class _Runner:
        def run(self, request, cancel_token=None):
            return SimpleNamespace(success=True, exit_code=0)

    monkeypatch.setattr("services.job_runner.JobRunner", _Runner)

    main.dispatch_command(SimpleNamespace(setup=False, cleanup=False, prime_with_folder=None, concept=None, retry_failed=False, merge=None, project_name="demo", pdf_folder=None, analyze_only=True, generate_outline=False, generate_review=False, validate_review=False, generate_section=None, retry_review_failed=False, free_mode_profile=None, free_mode_idea=None, queue_file="output/_queue/queue.json", zotero_report=None, library_path=None))

    stdout = capsys.readouterr().out
    assert "[legacy-shell]" in stdout
    assert "main.py" in stdout


def test_setup_wizard_prints_legacy_notice(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(
        setup_wizard,
        "detect_runtime_environment",
        lambda: SimpleNamespace(
            display_name="conda:test",
            executable="python.exe",
            needs_isolation_recommendation=False,
        ),
    )
    monkeypatch.setattr(setup_wizard, "read_env_file", lambda _path: {})
    monkeypatch.setattr(
        setup_wizard,
        "_load_existing_config_sections",
        lambda _path: {
            "Paths": {"zotero_report": "", "library_path": "", "output_path": "./output"},
            "Primary_Reader_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Backup_Reader_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Writer_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Outline_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Free_Mode_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Validator_API": {"api_key": "loaded_from_.env_file", "model": "", "api_base": ""},
            "Performance": {},
            "Retry_Settings": {},
            "Stage2_Retry": {},
            "Preprocess": {},
            "Validation": {},
            "Styling": {},
            "API_Parameters": {},
        },
    )
    monkeypatch.setattr(setup_wizard, "_collect_api_section", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "_collect_retry_section", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "_collect_preprocess_section", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "_collect_validation_section", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "_collect_simple_fields", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "_collect_api_parameters", lambda *args, **kwargs: None)
    monkeypatch.setattr(setup_wizard, "normalize_for_save", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(setup_wizard, "save_config_and_env", lambda *args, **kwargs: None)
    monkeypatch.setattr("builtins.input", lambda _="": "")

    setup_wizard.run_setup_wizard(config_path=str(tmp_path / "config.ini"), env_path=str(tmp_path / ".env"))

    stdout = capsys.readouterr().out
    assert "[legacy-shell]" in stdout
    assert "setup_wizard.py" in stdout


def test_job_runner_logs_legacy_notice(monkeypatch, caplog, tmp_path) -> None:
    output_dir = tmp_path / "output"

    class _DummyLogger:
        def info(self, *_args, **_kwargs):
            pass

        def warning(self, *_args, **_kwargs):
            pass

        def error(self, *_args, **_kwargs):
            pass

        def success(self, *_args, **_kwargs):
            pass

    class _Generator:
        def __init__(self, config_file, project_name, pdf_folder, queue_file=None, zotero_report=None, library_path=None):
            self.config = {"Paths": {"output_path": str(output_dir)}}
            self.logger = _DummyLogger()
            self.progress_tracker = None
            self.free_mode_profile_path = None
            self.free_mode_idea = None
            self.cancel_token = None

        def load_configuration(self):
            return True

        def bind_job_workspace(self, **kwargs):
            self.job_workspace = kwargs["workspace"]
            self.summary_file = kwargs["workspace"].artifact_path(f"{kwargs['workspace'].project_name}_summaries.json")

        def _get_concept_profile_file_path(self):
            return self.job_workspace.artifact_path("concept_profile.json")

        def load_existing_summaries(self):
            return True

    monkeypatch.setattr(main, "LiteratureReviewGenerator", _Generator)
    monkeypatch.setattr(main, "handle_stage_one_mode", lambda *_args, **_kwargs: True)

    caplog.set_level("WARNING")
    result = JobRunner().run(
        JobRunRequest(
            config="config.ini",
            project_name="demo",
            pdf_folder=None,
            action="analyze",
        )
    )

    assert result.success is True
    assert any("compatibility-only" in record.message for record in caplog.records)
