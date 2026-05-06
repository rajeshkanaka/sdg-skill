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
    inline_check_count = sum(
        1 for t in schema.tables for c in t.columns if c.inline_check
    )
    assert table_check_count + inline_check_count >= 4


def test_parses_delta_astra(schema_delta_astra):
    schema = parse_schema_file(schema_delta_astra)
    assert len(schema.tables) >= 15
    fk_count = sum(len(t.foreign_keys) for t in schema.tables)
    # Real-world schemas (like this one) put FKs in ALTER TABLE. We pick them up.
    assert fk_count >= 40
    has_check = any(
        t.checks or any(c.inline_check for c in t.columns) for t in schema.tables
    )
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
        fk.parent_table == "users" and fk.columns == ("author_id",)
        for fk in posts.foreign_keys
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
                assert (
                    pos[fk.parent_table] < pos[table.name]
                ), f"{fk.parent_table} must come before {table.name}"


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


def test_multi_column_unique_extracted():
    """Regression: sqlglot puts UNIQUE(a,b) cols in node.this as a Schema —
    not as Column children. The naive ``find_all(exp.Column)`` walk returned
    empty, producing ``UNIQUE ()`` in the rendered skills.md and breaking the demo."""
    sql = """
    CREATE TABLE roles (
        id UUID PRIMARY KEY,
        user_id UUID NOT NULL,
        role_id UUID NOT NULL,
        UNIQUE (user_id, role_id)
    );
    """
    schema = parse_schema(sql)
    roles = schema.table_by_name("roles")
    assert roles is not None
    assert len(roles.uniques) == 1
    assert roles.uniques[0].columns == ("user_id", "role_id")


def test_named_multi_column_unique_extracted():
    """Same regression for the ``CONSTRAINT name UNIQUE (...)`` syntax."""
    sql = """
    CREATE TABLE roles (
        id UUID PRIMARY KEY,
        a UUID NOT NULL,
        b UUID NOT NULL,
        CONSTRAINT uq_ab UNIQUE (a, b)
    );
    """
    schema = parse_schema(sql)
    roles = schema.table_by_name("roles")
    assert roles is not None
    assert any(uq.columns == ("a", "b") for uq in roles.uniques)


def test_topo_with_back_edges_resolves_two_table_cycle():
    """Regression: Delta-Astra-shaped 2-table cycle. Plain Kahn's halts
    because both tables have unmet parents; the cycle-aware sort must
    emit *some* order plus mark the back-edge so the LLM can NULL it."""
    sql = """
    CREATE TABLE orgs (
        id UUID PRIMARY KEY,
        created_by UUID
    );
    CREATE TABLE users (
        id UUID PRIMARY KEY,
        org_id UUID NOT NULL
    );
    ALTER TABLE orgs ADD CONSTRAINT fk_orgs_creator
        FOREIGN KEY (created_by) REFERENCES users(id);
    ALTER TABLE users ADD CONSTRAINT fk_users_org
        FOREIGN KEY (org_id) REFERENCES orgs(id);
    """
    schema = parse_schema(sql)
    ordered, back_edges = schema.topological_order_with_back_edges()
    names = [t.name for t in ordered]
    assert set(names) == {"orgs", "users"}
    assert len(back_edges) == 1
    child, cols, parent = next(iter(back_edges))
    assert (child, parent) in {("orgs", "users"), ("users", "orgs")}
    assert len(cols) == 1


def test_topo_orders_delta_astra_correctly(schema_delta_astra):
    """The bug that broke the demo: tblAnnotations has 4 FKs and was
    emitted FIRST under the old alphabetical fallback, making every FK
    point at a table the LLM had not yet seen. The cycle-aware sort with
    ``min unmet deps`` heuristic must put leaf-tables (no FKs) early and
    fan-in tables (many FKs) late."""
    schema = parse_schema_file(schema_delta_astra)
    ordered, back_edges = schema.topological_order_with_back_edges()
    pos = {t.name: i for i, t in enumerate(ordered)}
    assert "tblAnnotations" in pos
    assert "tblCustOrganizations" in pos
    assert "tblUserMaster" in pos
    assert pos["tblAnnotations"] > pos["tblCustOrganizations"]
    assert pos["tblAnnotations"] > pos["tblUserMaster"]
    assert pos["tblAnnotations"] > pos["tblProjects"]
    # tblComments / tblMeasurements / tblAnnotations are all fan-in tables
    # that depend on tblUserMaster — they must come after it.
    for child in ("tblComments", "tblMeasurements", "tblAnnotations"):
        assert (
            pos[child] > pos["tblUserMaster"]
        ), f"{child} must come after tblUserMaster"
    # Cycle is real (tblCustOrganizations.iCreatedBy ⇄ tblUserMaster) —
    # the sort must surface at least one back-edge.
    assert len(back_edges) >= 1


def test_topo_back_edges_empty_for_dag(schema_library):
    """Sanity check: a DAG schema produces no back-edges."""
    schema = parse_schema_file(schema_library)
    _, back_edges = schema.topological_order_with_back_edges()
    assert back_edges == set()
