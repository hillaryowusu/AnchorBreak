"""Tests for structured JSON output parsing."""

from anchorbreak.schemas import Hypothesis
from anchorbreak.structured_output import parse_structured_response, schema_instruction


def test_schema_instruction_contains_title():
    text = schema_instruction(Hypothesis)
    assert "hypothesis_id" in text
    assert "JSON schema" in text


def test_parse_fenced_json():
  raw = """```json
{
  "hypothesis_id": "hyp_001",
  "title": "Test",
  "family": "optimization",
  "rationale": "Because",
  "proposed_change": "Change weight",
  "expected_effect": "Higher score"
}
```"""
  hyp = parse_structured_response(raw, Hypothesis)
  assert hyp.hypothesis_id == "hyp_001"
  assert hyp.family == "optimization"


def test_parse_embedded_json():
    raw = 'Here is the result:\n{"hypothesis_id":"hyp_002","title":"T","family":"arch","rationale":"r","proposed_change":"p","expected_effect":"e"}'
    hyp = parse_structured_response(raw, Hypothesis)
    assert hyp.hypothesis_id == "hyp_002"
    assert hyp.family == "architecture"
