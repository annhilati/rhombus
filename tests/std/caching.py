import hashlib

from rhombus import Density, rho, vanilla
from rhombus.library.vanilla import types as vt
from rhombus.std import caching, coords


def test_coords_x_v80_reference():
    """Reference test: `coords.x()` at datapack version 80 uses manual unicoords + caching.optimize()."""
    prev_versions = dict(rho.versions)
    try:
        rho.require({vanilla: 80})
        df = coords.x().build()
        serialized = df.serialize_toplevel()
        digest = hashlib.sha256(repr(serialized).encode()).hexdigest()

        assert isinstance(df, vt.Reference)
        assert digest == "5ca75c583a5216ffb082fa793a698112389b2ca1c1d21554f7c0d48235f120cb"
    finally:
        rho.versions = prev_versions


def test_cache_where_respects_expensive_nodes_and_deduplicates():
    """cache_where shares optimize()'s engine: caches expensive small nodes, respects saved_evals & unwrapping."""
    n = Density(vt.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
    expr = n + n
    cached = caching.cache_where(
        expr,
        target_types=[vt.old_blended_noise],
        min_size=12,
        min_occurrences=2,
    ).build()

    assert isinstance(cached, vt.add)
    assert isinstance(cached.left, vt.Reference)
    assert cached.left == cached.right
    assert isinstance(cached.left.definition, vt.cache)
    assert isinstance(cached.left.definition.input, vt.old_blended_noise)


def test_cache_where_can_disable_expensive_override():
    """With include_expensive=False, small expensive nodes below min_size are not cached."""
    n = Density(vt.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
    expr = n + n
    uncached = caching.cache_where(
        expr,
        target_types=[vt.old_blended_noise],
        min_size=12,
        min_occurrences=2,
        include_expensive=False,
    ).build()

    assert isinstance(uncached, vt.add)
    assert isinstance(uncached.left, vt.old_blended_noise)


def test_cache_where_respects_dont_cache_inside():
    """cache_where ignores occurrences inside domain_warp.input (DONT_CACHE_INSIDE)."""
    prev_versions = dict(rho.versions)
    try:
        rho.require({vanilla: 125.1})
        n = Density(vt.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
        warped = Density(vt.domain_warp(input=n.build(), offset_x=n.build(), offset_y=0.0, offset_z=0.0))
        res = caching.cache_where(
            warped,
            target_types=[vt.old_blended_noise],
            min_occurrences=2,
        ).build()

        # Only offset_x is in the outer context (1 occurrence) and input is isolated, so nothing is cached
        assert isinstance(res, vt.domain_warp)
        assert isinstance(res.input, vt.old_blended_noise)
        assert isinstance(res.offset_x, vt.old_blended_noise)
    finally:
        rho.versions = prev_versions
