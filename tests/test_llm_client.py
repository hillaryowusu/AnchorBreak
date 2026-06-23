"""Tests for LLM client implementations."""

from __future__ import annotations

import pytest

from anchorbreak.llm_client import LoggingLLMClient, MockLLMClient
from anchorbreak.schemas import CodeEdit, Hypothesis


def test_mock_llm_hypothesis():
    client = MockLLMClient()
    result = client.generate_structured(
        "system", "user", Hypothesis, metadata={"purpose": "hypothesis", "experiment_index": "0"}
    )
    assert result.hypothesis_id == "hyp_001"
    assert result.family == "feature_engineering"


def test_mock_llm_code_edit():
    client = MockLLMClient()
    result = client.generate_structured(
        "system", "user", CodeEdit, metadata={"purpose": "code_edit", "experiment_index": "0"}
    )
    assert "method.py" in result.files_modified
    assert "x3 = float(features" in result.patch


def test_mock_llm_repair():
    client = MockLLMClient()
    result = client.generate_structured(
        "system", "user", CodeEdit, metadata={"purpose": "repair"}
    )
    assert "+    return prediction\n" in result.patch or result.patch.endswith("return prediction\n")


def test_logging_client_saves_artifacts(tmp_path):
    inner = MockLLMClient()
    logging_client = LoggingLLMClient(client=inner, run_dir=tmp_path)
    logging_client.generate_structured(
        "sys", "usr", Hypothesis, metadata={"purpose": "hypothesis", "experiment_index": "0"}
    )
    assert (tmp_path / "prompts").exists()
    assert (tmp_path / "responses").exists()
    assert list((tmp_path / "prompts").glob("*_system.txt"))
