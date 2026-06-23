"""Run reporting and summary generation."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import yaml

from anchorbreak.anchor_detector import compute_anchor_metrics
from anchorbreak.config import AppConfig
from anchorbreak.diversity import (
    distinct_families,
    dominant_family_fraction,
    first_family_fraction,
    normalized_entropy,
)
from anchorbreak.evidence_ledger import EvidenceLedger
from anchorbreak.metrics import absolute_improvement, relative_improvement
from anchorbreak.schemas import RunMetadata, RunSummary


def _atomic_write(path: Path, content: str) -> None:
    """Write a file atomically via temp replacement."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _load_config_from_run(run_dir: Path) -> AppConfig | None:
    """Load resolved config from a run directory."""
    config_path = run_dir / "config.resolved.yaml"
    if not config_path.exists():
        return None
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig.model_validate(data)


def _load_run_metadata(run_dir: Path) -> RunMetadata | None:
    path = run_dir / "run_metadata.json"
    if not path.exists():
        return None
    return RunMetadata.model_validate_json(path.read_text(encoding="utf-8"))


def generate_report(run_dir: Path) -> RunSummary:
    """Generate all report artifacts for a run."""
    run_dir = run_dir.resolve()
    ledger = EvidenceLedger(run_dir)
    config = _load_config_from_run(run_dir)
    run_metadata = _load_run_metadata(run_dir)

    experiments = ledger.get_all_experiments()
    completed = ledger.get_completed_experiments()
    failed = [e for e in experiments if e.status == "failed"]
    invalid = [e for e in experiments if e.status in ("invalid", "timed_out", "rejected_by_safety")]

    run_id = run_dir.name
    condition = config.condition if config else "anchorbreak"
    task_name = config.task.name if config else "unknown"
    budget = config.experiment.budget if config else 0
    direction = config.metric.direction if config else "maximize"

    # Baseline metric from first baseline experiment or metadata
    baseline_metric = 0.0
    baseline_exps = [e for e in completed if e.experiment_id == "baseline"]
    if baseline_exps and baseline_exps[0].metric_value is not None:
        baseline_metric = baseline_exps[0].metric_value
    elif completed:
        for e in completed:
            if e.baseline_metric is not None:
                baseline_metric = e.baseline_metric
                break

    best_exp = ledger.get_best_experiment(direction)
    best_metric = best_exp.metric_value if best_exp and best_exp.metric_value is not None else baseline_metric
    best_id = best_exp.experiment_id if best_exp else None

    abs_imp = absolute_improvement(best_metric, baseline_metric, direction)
    rel_imp = relative_improvement(best_metric, baseline_metric, direction)

    agent_config = config.agent if config else None
    anchor = compute_anchor_metrics(
        experiments,
        agent_config,  # type: ignore[arg-type]
        metric_direction=direction,
    ) if agent_config else None

    total_runtime = sum(e.runtime_seconds for e in experiments)
    repaired = sum(1 for e in experiments if e.repair_of_experiment_id is not None)
    repairable = sum(1 for e in failed if e.error_type not in ("protected_file_violation", "path_traversal"))
    recovery_rate = repaired / max(repairable, 1) if repairable > 0 else 0.0

    summary = RunSummary(
        run_id=run_id,
        condition=condition,  # type: ignore[arg-type]
        task_name=task_name,
        experiment_budget=budget,
        completed_experiments=len(completed),
        failed_experiments=len(failed),
        invalid_experiments=len(invalid),
        baseline_metric=baseline_metric,
        best_metric=best_metric,
        best_experiment_id=best_id,
        absolute_improvement=abs_imp,
        relative_improvement=rel_imp,
        improvement_per_experiment=abs_imp / max(len(completed), 1),
        distinct_families=distinct_families(experiments),
        normalized_family_entropy=normalized_entropy(experiments),
        first_family_fraction=first_family_fraction(experiments),
        dominant_family_fraction=dominant_family_fraction(experiments),
        premature_convergence_score=anchor.premature_convergence_score if anchor else 0.0,
        repaired_failures=repaired,
        recovery_rate=recovery_rate,
        total_runtime_seconds=total_runtime,
        estimated_api_cost=None,
        benchmark_version=run_metadata.benchmark_version if run_metadata else None,
        benchmark_hash=run_metadata.task_repo_hash if run_metadata else None,
        benchmark_kind=run_metadata.benchmark_kind if run_metadata else None,
        score_range_min=run_metadata.score_range_min if run_metadata else 0.0,
        score_range_max=run_metadata.score_range_max if run_metadata else 1.0,
        hidden_evaluation=run_metadata.hidden_evaluation if run_metadata else False,
    )

    _write_summary_json(run_dir, summary)
    _write_summary_md(run_dir, summary, experiments, config)
    ledger.export_csv(run_dir / "experiments.csv")
    _write_score_trajectory(run_dir, experiments, baseline_metric, direction)
    _write_research_tree(run_dir, experiments, baseline_metric)

    return summary


def _write_summary_json(run_dir: Path, summary: RunSummary) -> None:
    _atomic_write(run_dir / "summary.json", summary.model_dump_json(indent=2))


def _write_summary_md(
    run_dir: Path,
    summary: RunSummary,
    experiments: list,
    config: AppConfig | None,
) -> None:
    lines = [
        f"# Run Summary: {summary.run_id}",
        "",
        "## 1. Run Overview",
        f"- Condition: {summary.condition}",
        f"- Task: {summary.task_name}",
        f"- Completed: {summary.completed_experiments}/{summary.experiment_budget}",
        "",
        "## 2. Task and Metric",
        f"- Metric: {config.metric.name if config else 'unknown'} ({config.metric.direction if config else 'maximize'})",
        f"- Benchmark version: {summary.benchmark_version or 'unknown'}",
        f"- Benchmark kind: {summary.benchmark_kind or 'unknown'}",
        f"- Benchmark hash: {summary.benchmark_hash or 'unknown'}",
        f"- Score range: [{summary.score_range_min:.1f}, {summary.score_range_max:.1f}]",
        f"- Hidden evaluation: {summary.hidden_evaluation}",
        "",
        "## 3. Starting Baseline",
        f"- Baseline metric: {summary.baseline_metric:.4f}",
        "",
        "## 4. Experiment Budget",
        f"- Budget: {summary.experiment_budget}",
        "",
        "## 5. Experiment Table",
        "See experiments.csv for full details.",
        "",
        "## 6. Best Method",
        f"- Best experiment: {summary.best_experiment_id or 'N/A'}",
        f"- Best metric: {summary.best_metric:.4f}",
        "",
        "## 7. Score Improvement",
        f"- Absolute: {summary.absolute_improvement:.4f}",
        f"- Relative: {summary.relative_improvement:.4f}" if summary.relative_improvement is not None else "- Relative: N/A",
        "",
        "## 8. Hypothesis-Family Distribution",
        f"- Distinct families: {summary.distinct_families}",
        "",
        "## 9. Premature-Convergence Metrics",
        f"- Score: {summary.premature_convergence_score:.4f}",
        f"- First-family fraction: {summary.first_family_fraction:.4f}",
        f"- Dominant-family fraction: {summary.dominant_family_fraction:.4f}",
        f"- Normalized entropy: {summary.normalized_family_entropy:.4f}",
        "",
        "## 10. Failed Experiments",
        f"- Failed: {summary.failed_experiments}",
        f"- Invalid: {summary.invalid_experiments}",
        "",
        "## 11. Repair Outcomes",
        f"- Repaired: {summary.repaired_failures}",
        f"- Recovery rate: {summary.recovery_rate:.4f}",
        "",
        "## 12. Runtime and Cost",
        f"- Total runtime: {summary.total_runtime_seconds:.2f}s",
        f"- Estimated API cost: {summary.estimated_api_cost or 'N/A'}",
        "",
        "## 13. Main Lessons",
        "Phase 1 baseline evaluation run.",
        "",
        "## 14. Limitations",
        "Single-run hackathon evaluation. Additional tasks and seeds needed before generalizing.",
    ]
    _atomic_write(run_dir / "summary.md", "\n".join(lines) + "\n")


def _write_score_trajectory(
    run_dir: Path,
    experiments: list,
    baseline_metric: float,
    direction: str,
) -> None:
    from anchorbreak.metrics import is_better

    path = run_dir / "score_trajectory.csv"
    tmp = path.with_suffix(".tmp")
    completed = sorted(
        [e for e in experiments if e.status == "completed" and e.metric_value is not None],
        key=lambda e: e.created_at,
    )

    best_so_far = baseline_metric
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["experiment_number", "experiment_id", "metric", "best_so_far", "family", "condition"],
        )
        writer.writeheader()
        writer.writerow({
            "experiment_number": 0,
            "experiment_id": "baseline",
            "metric": baseline_metric,
            "best_so_far": baseline_metric,
            "family": "baseline",
            "condition": completed[0].condition if completed else "anchorbreak",
        })
        for i, exp in enumerate(completed, 1):
            assert exp.metric_value is not None
            if is_better(exp.metric_value, best_so_far, direction):  # type: ignore[arg-type]
                best_so_far = exp.metric_value
            writer.writerow({
                "experiment_number": i,
                "experiment_id": exp.experiment_id,
                "metric": exp.metric_value,
                "best_so_far": best_so_far,
                "family": exp.family,
                "condition": exp.condition,
            })
    tmp.replace(path)


def _write_research_tree(
    run_dir: Path,
    experiments: list,
    baseline_metric: float,
) -> None:
    nodes = [{
        "id": "baseline",
        "label": "Starter baseline",
        "family": "baseline",
        "metric": baseline_metric,
        "status": "completed",
    }]
    edges = []

    for exp in experiments:
        if exp.experiment_id == "baseline":
            continue
        nodes.append({
            "id": exp.experiment_id,
            "label": exp.hypothesis_id,
            "family": exp.family,
            "metric": exp.metric_value,
            "status": exp.status,
        })
        parent = exp.parent_experiment_id or "baseline"
        edges.append({
            "source": parent,
            "target": exp.experiment_id,
            "relation": "proposed_from",
        })

    tree = {"nodes": nodes, "edges": edges}
    _atomic_write(run_dir / "research_tree.json", json.dumps(tree, indent=2))
