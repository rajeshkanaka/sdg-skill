apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: gates-fault-g05-xor-parent
  description: Fault fixture targeting G05 — comment.post_id and comment.author_id are XOR.
  owner: sdg-skill-tests
spec:
  schema_reference:
    path: ./schema.sql
    sha256: 0000000000000000000000000000000000000000000000000000000000000000
    ddl_flavor: postgresql
  relationships:
    - kind: xor_parent
      table: comments
      columns: [post_id, author_id]
  tables:
    authors:
      rows:
        min: 2
        max: 6
    posts:
      rows:
        min: 2
        max: 6
    comments:
      rows:
        min: 3
        max: 8
