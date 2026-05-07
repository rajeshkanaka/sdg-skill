apiVersion: sdg-skill.io/v1
kind: DatasetContract
metadata:
  name: gates-fault-g06-file-url-domain
  description: Fault fixture for G06 — files.file_url must live under approved CDN domains.
  owner: sdg-skill-tests
spec:
  schema_reference:
    path: ./schema.sql
    sha256: 0000000000000000000000000000000000000000000000000000000000000000
    ddl_flavor: postgresql
  relationships:
    - kind: file_url_domain
      table: files
      column: file_url
      allowed_domains: [cdn.example.com, files.example.org]
  tables:
    files:
      rows:
        min: 3
        max: 8
