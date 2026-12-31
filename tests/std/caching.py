import hashlib
import warnings

from rhombus import Density, engine, rho, vanilla
from rhombus.library.vanilla import density_function_types as dft
from rhombus.std import caching, coords


def test_coords_x_v80_reference():
    """Reference test: `coords.x()` at datapack version 80 uses manual unicoords + caching.optimize()."""
    prev_versions = dict(rho.versions)
    try:
        rho.require({vanilla: 80})
        df = coords.x().build()
        serialized = df.serialize_toplevel()
        digest = hashlib.sha256(repr(serialized).encode()).hexdigest()

        assert isinstance(df, dft.Reference)
        assert digest == "5ca75c583a5216ffb082fa793a698112389b2ca1c1d21554f7c0d48235f120cb"
    finally:
        rho.versions = prev_versions


def test_cache_where_respects_expensive_nodes_and_deduplicates():
    """cache_where shares insert_caches(): caches expensive small targets and unwraps nested references."""
    n = Density(dft.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
    expr = n + n
    cached = caching.cache_where(
        expr,
        targets=(n,),
        min_size=12,
        min_occurrences=2,
    ).build()

    assert isinstance(cached, dft.add)
    assert isinstance(cached.left, dft.Reference)
    assert cached.left == cached.right
    assert isinstance(cached.left.definition, dft.cache)
    assert isinstance(cached.left.definition.input, dft.old_blended_noise)


def test_cache_where_empty_targets_is_noop():
    """With empty targets, cache_where does not mutate or cache anything inside the input."""
    n = Density(dft.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
    expr = n + n
    res = caching.cache_where(expr).build()

    assert isinstance(res, dft.add)
    assert isinstance(res.left, dft.old_blended_noise)
    assert isinstance(res.right, dft.old_blended_noise)


def test_cache_where_respects_dont_cache_inside():
    """cache_where ignores occurrences inside domain_warp.input (DONT_CACHE_INSIDE)."""
    prev_versions = dict(rho.versions)
    try:
        rho.require({vanilla: 125.1})
        n = Density(dft.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
        warped = Density(dft.domain_warp(input=n.build(), offset_x=n.build(), offset_y=0.0, offset_z=0.0))
        res = caching.cache_where(
            warped,
            targets=(n,),
            min_occurrences=2,
        ).build()

        # Only offset_x is in the outer context (1 occurrence) and input is isolated, so nothing is cached
        assert isinstance(res, dft.domain_warp)
        assert isinstance(res.input, dft.old_blended_noise)
        assert isinstance(res.offset_x, dft.old_blended_noise)
    finally:
        rho.versions = prev_versions


def test_insert_caches_supports_type_and_size_conditions():
    """engine.insert_caches directly handles type-based and size-only conditions."""
    n = Density(dft.old_blended_noise(1.0, 1.0, 80.0, 160.0, 8.0))
    expr = (n + n).build()
    uncached, _ = engine.insert_caches(
        expr,
        engine.Conditions.is_of_type(dft.old_blended_noise),
        engine.Conditions.occurrences_satisfy(lambda c: c >= 2),
        engine.Conditions.size_satisfies(lambda s: s >= 12),
    )

    assert isinstance(uncached, dft.add)
    assert isinstance(uncached.left, dft.old_blended_noise)


def test_legacy_caches_fallback_in_modern_versions():
    """Legacy caches use legacy nodes below 118 and fall back to dft.cache in 118+."""
    prev_versions = dict(rho.versions)
    try:
        expr = Density("in")

        rho.require({vanilla: 80})
        assert isinstance(caching.cache_2d(expr).build().definition, dft.cache_2d)
        assert isinstance(caching.flat_cache(expr).build().definition, dft.flat_cache)
        assert isinstance(caching.cache_all_in_cell(expr).build().definition, dft.cache_all_in_cell)

        rho.require({vanilla: 125.1})
        assert isinstance(caching.cache_all_in_cell(expr).build(), dft.cache)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            assert isinstance(caching.cache_2d(expr).build(), dft.cache)
            assert isinstance(caching.flat_cache(expr).build(), dft.cache)
            assert len(caught) == 2
    finally:
        rho.versions = prev_versions
