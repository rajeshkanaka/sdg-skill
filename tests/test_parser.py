from __future__ import annotations

from sdg_skill.parser.schema_hash import canonicalise, schema_hash
from sdg_skill.parser.schema_parser import parse_schema, parse_schema_file


def test_parses_toy_schema(schema_toy):
    schema = parse_schema_file(schema_toy)
    names = [t.name for t in schema.tables]
    assert names == ["authors", "posts"]
    posts = schema.table_by_name("posts")
    assert posts is not None
    assert posts.primary_key == ("id",)
    assert any(fk.parent_table == "authors" for fk in posts.foreign_keys)
    assert any("status" in (col.name,) for col in posts.columns)
    status = posts.column_by_name("status")
    assert status is not None
    assert status.inline_check is not None
    assert status.nullable is False


def test_parses_library_schema_with_enum(schema_library):
    schema = parse_schema_file(schema_library)
    enum_names = [e.name for e in schema.enums]
    assert "loan_status" in enum_names
    loans = schema.table_by_name("loans")
    assert loans is not None
    status = loans.column_by_name("status")
    assert status is not None
    assert status.enum_name == "loan_status"
    table_check_count = sum(len(t.checks) for t in schema.tables)
    inline_check_count = sum(1 for t in schema.tables for c in t.columns if c.inline_check)
    assert table_check_count + inline_check_count >= 4


def test_parses_delta_astra(schema_delta_astra):
    schema = parse_schema_file(schema_delta_astra)
    assert len(schema.tables) >= 15
    fk_count = sum(len(t.foreign_keys) for t in schema.tables)
    # Real-world schemas (like this one) put FKs in ALTER TABLE. We pick them up.
    assert fk_count >= 40
    has_check = any(t.checks or any(c.inline_check for c in t.columns) for t in schema.tables)
    assert has_check


def test_parses_identity_column():
    sql = """
    CREATE TABLE accounts (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        balance NUMERIC(12, 2) NOT NULL DEFAULT 0
    );
    """
    schema = parse_schema(sql)
    accounts = schema.table_by_name("accounts")
    assert accounts is not None
    id_col = accounts.column_by_name("id")
    assert id_col is not None
    assert id_col.is_identity is True
    assert id_col.nullable is False


def test_parses_generated_column():
    sql = """
    CREATE TABLE orders (
        id SERIAL PRIMARY KEY,
        price NUMERIC(10, 2) NOT NULL,
        tax NUMERIC(10, 2) NOT NULL,
        total NUMERIC(10, 2) GENERATED ALWAYS AS (price + tax) STORED
    );
    """
    schema = parse_schema(sql)
    orders = schema.table_by_name("orders")
    assert orders is not None
    total = orders.column_by_name("total")
    assert total is not None
    assert total.is_generated is True


def test_alter_table_foreign_keys_are_merged():
    sql = """
    CREATE TABLE users (id SERIAL PRIMARY KEY, name TEXT);
    CREATE TABLE posts (id SERIAL PRIMARY KEY, author_id INT NOT NULL);
    ALTER TABLE "posts"
        ADD CONSTRAINT "fk_posts_author"
        FOREIGN KEY ("author_id") REFERENCES "users"("id");
    """
    schema = parse_schema(sql)
    posts = schema.table_by_name("posts")
    assert posts is not None
    assert any(
        fk.parent_table == "users" and fk.columns == ("author_id",) for fk in posts.foreign_keys
    )


def test_alter_table_with_schema_qualifier():
    sql = """
    CREATE TABLE users (id SERIAL PRIMARY KEY);
    CREATE TABLE posts (id SERIAL PRIMARY KEY, author_id INT);
    ALTER TABLE public.posts
        ADD CONSTRAINT fk_posts_author
        FOREIGN KEY (author_id) REFERENCES public.users(id);
    """
    schema = parse_schema(sql)
    posts = schema.table_by_name("posts")
    assert posts is not None
    assert any(fk.parent_table == "users" for fk in posts.foreign_keys)


def test_topological_order_parents_before_children(schema_library):
    schema = parse_schema_file(schema_library)
    ordered = schema.topological_order()
    pos = {t.name: i for i, t in enumerate(ordered)}
    for table in ordered:
        for fk in table.foreign_keys:
            if fk.parent_table in pos:
                assert pos[fk.parent_table] < pos[table.name], (
                    f"{fk.parent_table} must come before {table.name}"
                )


def test_table_and_column_comments_attach(schema_toy):
    schema = parse_schema_file(schema_toy)
    authors = schema.table_by_name("authors")
    assert authors is not None
    assert authors.comment is not None
    name_col = authors.column_by_name("name")
    assert name_col is not None
    assert name_col.comment is not None


def test_canonicalise_strips_whitespace_and_comments():
    a = "CREATE TABLE t ( id INT );  -- comment"
    b = "create table t ( id int );"
    assert canonicalise(a) == canonicalise(b)


def test_schema_hash_stable_across_whitespace():
    a = "CREATE TABLE t (id INT);"
    b = "  CREATE\nTABLE\nt(id INT)  ;\n"
    assert schema_hash(a) == schema_hash(b)
    assert schema_hash(a).startswith("sha256:")
    assert len(schema_hash(a).split(":", 1)[1]) == 64
