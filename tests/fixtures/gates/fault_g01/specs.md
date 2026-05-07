apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: gates-fault-g01-row-count-low
  description: Fault fixture for G01 — posts row count below the declared min.
  owner: sdg-skill-tests
spec:
  schema_reference:
    path: ./schema.sql
    sha256: 0000000000000000000000000000000000000000000000000000000000000000
    ddl_flavor: postgresql
  tables:
    authors:
      rows:
        min: 4
        max: 8
    posts:
      rows:
        min: 5
        max: 12
