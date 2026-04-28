-- library.sql — mid-complexity eval schema. ~5 tables, 1 enum, 2 CHECK constraints.

CREATE TYPE loan_status AS ENUM ('on_loan', 'returned', 'overdue', 'lost');

CREATE TABLE members (
    id          SERIAL PRIMARY KEY,
    full_name   TEXT        NOT NULL,
    email       TEXT        NOT NULL UNIQUE,
    joined_on   DATE        NOT NULL DEFAULT CURRENT_DATE,
    CHECK (length(full_name) BETWEEN 2 AND 120)
);

CREATE TABLE authors (
    id          SERIAL PRIMARY KEY,
    name        TEXT        NOT NULL,
    born_on     DATE,
    nationality TEXT
);

CREATE TABLE books (
    id          SERIAL PRIMARY KEY,
    isbn13      TEXT        NOT NULL UNIQUE,
    title       TEXT        NOT NULL,
    author_id   INTEGER     NOT NULL REFERENCES authors(id),
    published_year INTEGER  NOT NULL,
    CHECK (published_year BETWEEN 1450 AND 2100),
    CHECK (length(isbn13) = 13)
);

CREATE TABLE copies (
    id          SERIAL PRIMARY KEY,
    book_id     INTEGER     NOT NULL REFERENCES books(id),
    barcode     TEXT        NOT NULL UNIQUE,
    acquired_on DATE        NOT NULL
);

CREATE TABLE loans (
    id          SERIAL PRIMARY KEY,
    copy_id     INTEGER     NOT NULL REFERENCES copies(id),
    member_id   INTEGER     NOT NULL REFERENCES members(id),
    borrowed_on DATE        NOT NULL,
    due_on      DATE        NOT NULL,
    returned_on DATE,
    status      loan_status NOT NULL DEFAULT 'on_loan',
    CHECK (due_on >= borrowed_on)
);

COMMENT ON TABLE  members IS 'Library members.';
COMMENT ON TABLE  loans   IS 'Per-copy borrow events.';
COMMENT ON COLUMN loans.status IS 'Lifecycle of the loan.';
