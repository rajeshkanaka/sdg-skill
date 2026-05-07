apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: gates-positive-fixture
  description: Positive fixture for the G01..G08 gate orchestrator tests.
  owner: sdg-skill-tests
spec:
  schema_reference:
    path: ./schema.sql
    sha256: 0000000000000000000000000000000000000000000000000000000000000000
    ddl_flavor: postgresql
  null_policy:
    mechanism: MAR
    per_column:
      - table: posts
        column: published_at
        rate: 0.30
  tables:
    authors:
      rows:
        min: 4
        max: 8
    posts:
      rows:
        min: 5
        max: 12
