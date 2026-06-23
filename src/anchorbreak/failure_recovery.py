"""Failure classification and repair for experiments."""

from __future__ import annotations

import logging
from pathlib import Path

from anchorbreak.code_editor import validate_and_apply_edit
from anchorbreak.config import AppConfig
from anchorbreak.experiment_runner import truncate_log
from anchorbreak.llm_client import LLMClient
from anchorbreak.prompt_loader import load_prompt
from anchorbreak.schemas import CodeEdit, ExperimentPlan, ExperimentResult, Hypothesis, SubprocessResult

logger = logging.getLogger(__name__)

NON_REPAIRABLE = {
    "protected_file_violation",
    "path_traversal",
    "unsafe_command",
    "evaluation_modification",
}


def classify_failure(
    return_code: int | None,
    timed_out: bool,
    stdout: str,
    stderr: str,
    safety_rejected: bool = False,
    patch_failed: bool = False,
    syntax_failed: bool = False,
    invalid_metric: bool = False,
) -> str:
    """Classify an experiment failure into a category."""
    if safety_rejected:
        return "protected_file_violation" if "protected" in stderr.lower() else "unsafe_command"
    if patch_failed:
        return "patch_application_failure"
    if syntax_failed:
        return "syntax_error"
    if timed_out:
        return "timeout"
    if invalid_metric:
        return "invalid_metric"

    combined = f"{stdout}\n{stderr}".lower()
    if "modulenotfounderror" in combined or "no module named" in combined:
        return "import_error"
    if "memoryerror" in combined or "out of memory" in combined:
        return "out_of_memory"
    if "syntaxerror" in combined:
        return "syntax_error"
    if return_code not in (None, 0):
        return "runtime_error"
    return "unknown_failure"


def is_repairable(error_type: str) -> bool:
    """Return True if the failure type may be repaired."""
    return error_type not in NON_REPAIRABLE


def attempt_repair(
    llm: LLMClient,
    config: AppConfig,
    hypothesis: Hypothesis,
    plan: ExperimentPlan,
    original_edit: CodeEdit,
    proc_result: SubprocessResult,
    workspace: Path,
    relevant_code: str,
) -> tuple[CodeEdit | None, str | None]:
    """Request and apply a minimal repair patch. Returns (edit, error)."""
    if not is_repairable(classify_failure(
        proc_result.return_code,
        proc_result.timed_out,
        proc_result.stdout,
        proc_result.stderr,
        patch_failed=True,
    )):
        return None, "Failure is not repairable"

    system_prompt = load_prompt(config.project_root, "diagnose_failure")  # type: ignore[arg-type]
    user_prompt = _build_repair_prompt(
        hypothesis,
        plan,
        original_edit,
        proc_result,
        relevant_code,
        config,
    )

    try:
        repair_edit = llm.generate_structured(
            system_prompt,
            user_prompt,
            CodeEdit,
            metadata={"purpose": "repair", "experiment_id": plan.experiment_id},
        )
    except Exception as exc:
        logger.error("Repair generation failed: %s", exc)
        return None, str(exc)

    safety, apply_result, validation = validate_and_apply_edit(
        workspace,
        repair_edit,
        config.task.editable_paths,
        config.task.protected_paths,
        config.experiment.max_patch_files,
        config.experiment.max_patch_lines,
    )
    if not safety.valid:
        return None, "; ".join(safety.reasons)
    if not apply_result.success:
        return None, apply_result.error_message
    if validation and not validation.success:
        return None, validation.error_message

    return repair_edit, None


def _build_repair_prompt(
    hypothesis: Hypothesis,
    plan: ExperimentPlan,
    original_edit: CodeEdit,
    proc_result: SubprocessResult,
    relevant_code: str,
    config: AppConfig,
) -> str:
    return (
        f"Hypothesis: {hypothesis.model_dump_json()}\n\n"
        f"Plan: {plan.model_dump_json()}\n\n"
        f"Original patch:\n{original_edit.patch}\n\n"
        f"Command: {' '.join(plan.command)}\n"
        f"Return code: {proc_result.return_code}\n"
        f"Stdout:\n{truncate_log(proc_result.stdout)}\n\n"
        f"Stderr:\n{truncate_log(proc_result.stderr)}\n\n"
        f"Relevant code:\n{relevant_code}\n\n"
        f"Editable paths: {config.task.editable_paths}\n"
        f"Protected paths: {config.task.protected_paths}\n"
    )
