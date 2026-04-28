-- toy_2tables.sql — minimal smoke schema. Author has many Posts.
-- Used by tests + the artefact-self-check job in CI.

CREATE TABLE authors (
    id          SERIAL PRIMARY KEY,
    name        TEXT        NOT NULL,
    email       TEXT        NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE  authors      IS 'A blog author.';
COMMENT ON COLUMN authors.name IS 'Display name (1–100 chars).';

CREATE TABLE posts (
    id          SERIAL PRIMARY KEY,
    author_id   INTEGER     NOT NULL REFERENCES authors(id),
    title       TEXT        NOT NULL,
    body        TEXT        NOT NULL,
    status      TEXT        NOT NULL CHECK (status IN ('draft', 'published', 'archived')),
    published_at TIMESTAMPTZ,
    CHECK (length(title) BETWEEN 1 AND 200)
);

COMMENT ON TABLE  posts        IS 'A blog post.';
COMMENT ON COLUMN posts.status IS 'Lifecycle state.';
