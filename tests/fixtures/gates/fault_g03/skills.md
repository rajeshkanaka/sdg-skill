---
name: gates-positive-fixture
description: Minimal skills.md used to drive the G09 well-formed gate in the positive fixture.
version: 0.1.0
schema_hash: sha256:0000000000000000000000000000000000000000000000000000000000000000
prompt_template_version: phase-0
allowed_providers: [vertex]
default_provider: vertex
emitted_at_utc: 2026-05-07T00:00:00Z
emitted_by: sdg-skill-tests
---

# §0. Role
Stand-in skill artifact used by the validator orchestrator tests. The body is intentionally short.

# §1. Output format
One CSV fence per table, in dependency order.

# §2. Volume
Authors: 5 rows. Posts: 8 rows.

# §3. Tables
authors and posts as declared in the parsed_schema.json sidecar.

# §4. Quality bar
Constraint integrity over realism for the test fixture.

# §5. Failure recovery
On a malformed fence, the loop retries once.

# §6. Emission protocol
Emit the CSV bodies and stop.
