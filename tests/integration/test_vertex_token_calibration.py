"""Real-LLM regression test for the v6 token-budget calibration.

This test exists because the previous unit-only coverage missed the v6
``MAX_TOKENS`` failure: per-cell token estimates were calibrated against
an idealised tokenizer and undercounted real Gemini-3 BPE for hex+hyphen
patterns by ~4x. UUID-heavy junction tables at production row counts
deterministically tripped ``finish_reason=MAX_TOKENS`` on first attempt
*and* on the 1.5x retry.

This test makes a single live call against ``gemini-3-flash-preview``,
asks it to emit a 100-row CSV for the ``tblUserRoles`` shape (5 UUID + 2
TIMESTAMPTZ + 1 BOOLEAN), and asserts that:

  - the request completes with ``finish_reason=STOP`` (not MAX_TOKENS),
  - the actual emitted candidate-token count is below our estimator's cap,
  - the cap our estimator reports for that shape exceeds the observed need.

This is gated on ``SDG_SKILL_RUN_NETWORK_TESTS=1`` because it costs a
fraction of a cent against Vertex. CI does not run it; opt in locally
when changing the estimator.
"""

from __future__ import annotations

import os
import re

import pytest

from sdg_skill.generator.token_budget import (
    FLOOR,
    HARD_CEILING,
    estimate_csv_output_tokens,
)
from sdg_skill.parser.types import Column, Table

_NETWORK_FLAG = "SDG_SKILL_RUN_NETWORK_TESTS"

pytestmark = pytest.mark.skipif(
    os.getenv(_NETWORK_FLAG) != "1",
    reason="live network test; opt in with SDG_SKILL_RUN_NETWORK_TESTS=1",
)


def _tbl_user_roles() -> Table:
    """The exact column shape that triggered the v6 MAX_TOKENS regression.

    5 UUID + 2 TIMESTAMPTZ + 1 BOOLEAN — a junction table where UUID
    density (5/8 = 62%) is the worst case for the estimator.
    """
    return Table(
        name="tblUserRoles",
        columns=(
            Column(name="iPKUserRoleId", sql_type="UUID", nullable=False),
            Column(name="iFKUserMasterId", sql_type="UUID", nullable=False),
            Column(name="iFKRoleMasterId", sql_type="UUID", nullable=False),
            Column(name="iCreatedBy", sql_type="UUID", nullable=True),
            Column(name="dtCreatedDate", sql_type="TIMESTAMPTZ", nullable=False),
            Column(name="iModifiedBy", sql_type="UUID", nullable=True),
            Column(name="dtModifiedDate", sql_type="TIMESTAMPTZ", nullable=False),
            Column(name="bLogicalDelete", sql_type="BOOLEAN", nullable=False),
        ),
    )


_PROBE_PROMPT = """You are emitting a synthetic test CSV for the table
`tblUserRoles`. Wrap the output in a fenced csv block exactly like:

```csv table=tblUserRoles
iPKUserRoleId,iFKUserMasterId,iFKRoleMasterId,iCreatedBy,dtCreatedDate,iModifiedBy,dtModifiedDate,bLogicalDelete
<row>
<row>
...
```

Emit EXACTLY 100 rows. Use:
  - synthetic UUIDs (any plausible UUID v4 shape) for the five UUID columns,
  - ISO-8601 UTC timestamps for the two TIMESTAMPTZ columns,
  - `true` or `false` for `bLogicalDelete`.

Do NOT narrate. Do NOT explain. Emit only the fenced csv block.
"""


def test_estimator_cap_exceeds_real_gemini_emission_for_uuid_heavy_junction() -> None:
    """The v6 regression: estimator must produce a cap >= actual Gemini-3
    emission for tblUserRoles at 100 rows. Before the v6 fix this was
    10,245 vs ~22,946 measured — failed with MAX_TOKENS deterministically.
    """
    from google import genai
    from google.genai import types as t

    junction = _tbl_user_roles()
    rows = 100
    cap = estimate_csv_output_tokens(junction, rows=rows)
    assert cap >= FLOOR, "FLOOR must apply"
    assert cap <= HARD_CEILING, "HARD_CEILING is the API limit"

    client = genai.Client()
    response = client.models.generate_content(
        model="gemini-3-flash-preview",
        contents=_PROBE_PROMPT,
        config=t.GenerateContentConfig(
            temperature=0.0,
            max_output_tokens=cap,
            thinking_config=t.ThinkingConfig(thinking_budget=0),
        ),
    )

    finish_reason = (
        response.candidates[0].finish_reason if response.candidates else None
    )
    assert str(finish_reason).endswith("STOP"), (
        f"Expected finish_reason=STOP; got {finish_reason}. The estimator's "
        f"cap of {cap} for 100 rows of tblUserRoles shape was insufficient. "
        f"This is the v6 MAX_TOKENS regression. Investigate per-cell costs "
        f"(particularly _UUID_TOKENS) in sdg_skill/generator/token_budget.py."
    )

    meta = response.usage_metadata
    candidate_tokens = int(meta.candidates_token_count or 0)
    thinking_tokens = int(meta.thoughts_token_count or 0)
    assert thinking_tokens == 0, (
        f"thinking_budget=0 was set; expected thoughts_token_count==0 "
        f"but got {thinking_tokens}. Vertex SDK contract may have changed."
    )
    assert cap >= candidate_tokens, (
        f"Estimator cap ({cap}) is below real Gemini emission "
        f"({candidate_tokens}) for tblUserRoles at 100 rows. The v6 RCA "
        f"calibrated _UUID_TOKENS=35; if this test fails, the calibration "
        f"has drifted again — see docs/plans/SPECS-MD-v6-REVIEW.md."
    )

    text = response.text or ""
    csv_match = re.search(
        r"```csv table=tblUserRoles\n(.*?)```",
        text,
        flags=re.DOTALL,
    )
    assert csv_match, "Response did not contain a fenced csv block"
    body = csv_match.group(1).strip().splitlines()
    data_rows = [line for line in body[1:] if line.strip()]
    assert len(data_rows) == rows, (
        f"Expected {rows} rows in emitted CSV; got {len(data_rows)}. "
        f"Token budget would have been blown earlier if model was truncated."
    )
