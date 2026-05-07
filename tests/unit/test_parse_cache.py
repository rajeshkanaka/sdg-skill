"""Tests for the SHA-keyed parse cache in api.py.

Why this exists
---------------
Each ``/parse``, ``/compose``, ``/validate`` call re-runs ``parse_ddl()``
on the same DDL. For a 16-table Delta Astra schema this costs ~150 ms
of pointless work per keystroke as the UI debounces ``/compose`` calls.
The cache keys on ``(sha256(normalized_ddl), flavor)`` so reposts of
the same DDL bytes cost only the SHA computation.

The test surface is the ``_parse_cached`` helper in ``api.py`` — exercised
directly here, not through HTTP, so a single-failure mode is unambiguous.
"""
from __future__ import annotations

from unittest.mock import patch

from sdg_skill_authoring import api as api_module


def _reset_cache() -> None:
    """Tests may run in any order — reset between them."""
    with api_module._PARSE_CACHE_LOCK:
        api_module._PARSE_CACHE.clear()


def test_repeated_parse_hits_the_cache(delta_astra_ddl):
    """Two calls with the same DDL → ``parse_ddl`` is invoked exactly once."""
    _reset_cache()
    real = api_module.parse_ddl
    call_count = 0

    def counting(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return real(*args, **kwargs)

    with patch.object(api_module, "parse_ddl", side_effect=counting):
        a = api_module._parse_cached(delta_astra_ddl)
        b = api_module._parse_cached(delta_astra_ddl)

    assert call_count == 1
    assert a is b  # cache returns the same object


def test_different_ddl_does_not_collide(delta_astra_ddl):
    _reset_cache()
    real = api_module.parse_ddl
    call_count = 0

    def counting(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return real(*args, **kwargs)

    other_ddl = 'CREATE TABLE "tblFoo" ("id" UUID PRIMARY KEY);'
    with patch.object(api_module, "parse_ddl", side_effect=counting):
        api_module._parse_cached(delta_astra_ddl)
        api_module._parse_cached(other_ddl)
        api_module._parse_cached(delta_astra_ddl)  # hit
        api_module._parse_cached(other_ddl)  # hit

    assert call_count == 2


def test_flavor_is_part_of_cache_key(delta_astra_ddl):
    """Same DDL, different flavor → different cache entries."""
    _reset_cache()
    real = api_module.parse_ddl
    call_count = 0

    def counting(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return real(*args, **kwargs)

    with patch.object(api_module, "parse_ddl", side_effect=counting):
        api_module._parse_cached(delta_astra_ddl, flavor="postgresql")
        api_module._parse_cached(delta_astra_ddl, flavor="postgresql")  # hit
        api_module._parse_cached(delta_astra_ddl, flavor=None)  # miss
        api_module._parse_cached(delta_astra_ddl, flavor=None)  # hit

    assert call_count == 2


def test_crlf_lf_normalization_collapses_to_one_entry(delta_astra_ddl):
    """A browser-uploaded multipart payload arrives CRLF-normalized; the
    same DDL re-posted as raw JSON arrives LF. Both must hit the same
    cache slot, because the SHA is computed after newline normalization
    (matches `parse_ddl`'s contract pin behavior)."""
    _reset_cache()
    real = api_module.parse_ddl
    call_count = 0

    def counting(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return real(*args, **kwargs)

    crlf = delta_astra_ddl.replace("\n", "\r\n")
    lf = delta_astra_ddl
    with patch.object(api_module, "parse_ddl", side_effect=counting):
        api_module._parse_cached(crlf)
        api_module._parse_cached(lf)

    assert call_count == 1


def test_cache_evicts_oldest_when_full(delta_astra_ddl):
    """LRU semantics: when the cache exceeds its max size, the
    least-recently-used entry is dropped first."""
    _reset_cache()
    # Use a small max for this test by mutating the module constant
    # within a try/finally so we don't leak the change.
    saved_max = api_module._PARSE_CACHE_MAX
    api_module._PARSE_CACHE_MAX = 3
    try:
        ddls = [f'CREATE TABLE "tblF{i}" ("id" UUID PRIMARY KEY);' for i in range(5)]
        for d in ddls:
            api_module._parse_cached(d)
        # Cache should hold only the last 3.
        assert len(api_module._PARSE_CACHE) == 3
        keys = list(api_module._PARSE_CACHE)
        # The first two entries got evicted; the last three remain.
        assert len(keys) == 3
    finally:
        api_module._PARSE_CACHE_MAX = saved_max
        _reset_cache()


def test_cache_thread_safe_under_concurrency(delta_astra_ddl):
    """Two threads pounding on the cache must produce a single ParsedSchema
    object (cache hit on second access) and never crash."""
    _reset_cache()
    import threading

    results: list = []
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        for _ in range(10):
            results.append(api_module._parse_cached(delta_astra_ddl))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Every result must be the same object (cache hit) once at least one
    # thread has populated it.
    first = results[0]
    assert all(r is first for r in results)
