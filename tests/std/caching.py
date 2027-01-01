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


def test_optimize_caches_expensive_splines_only():
    """Splines with >= 4 points are treated as expensive and cached when duplicated; 2-point splines are not."""
    coord = Density("in").build()
    small_spline = Density(dft.spline(dft.SplineConfig(
        coordinate=coord,
        points=[dft.SplinePoint(0.0, dft.constant(0.0), 0.0), dft.SplinePoint(1.0, dft.constant(1.0), 0.0)],
    )))
    large_spline = Density(dft.spline(dft.SplineConfig(
        coordinate=coord,
        points=[dft.SplinePoint(float(i), dft.constant(float(i)), 0.0) for i in range(4)],
    )))

    small_opt = caching.optimize(small_spline + small_spline).build()
    assert isinstance(small_opt, dft.add)
    assert isinstance(small_opt.left, dft.spline)

    large_opt = caching.optimize(large_spline + large_spline).build()
    assert isinstance(large_opt, dft.add)
    assert isinstance(large_opt.left, dft.Reference)
    assert isinstance(large_opt.left.definition, dft.cache)
    assert isinstance(large_opt.left.definition.input, dft.spline)


def test_optimize_traverses_spline_codec_structs():
    """CodecStructs (SplineConfig/SplinePoint) propagate expensive coordinates, nested splines, and dynamic values."""
    from rhombus import Noise, noise

    n = noise(Noise(-9, [1.0])).build()

    # 1. 2-point spline with expensive noise coordinate is recognized as expensive via CodecStruct traversal
    noise_coord_spline = Density(dft.spline(dft.SplineConfig(
        coordinate=n,
        points=[dft.SplinePoint(0.0, dft.constant(0.0), 0.0), dft.SplinePoint(1.0, dft.constant(1.0), 0.0)],
    )))
    opt1 = caching.optimize(noise_coord_spline + noise_coord_spline).build()
    assert isinstance(opt1, dft.add)
    assert isinstance(opt1.left, dft.Reference)
    assert isinstance(opt1.left.definition, dft.cache)

    # 2. Nested 2x2 spline is always treated as expensive
    inner = dft.SplineConfig(
        coordinate=Density("in_inner").build(),
        points=[dft.SplinePoint(0.0, dft.constant(0.0), 0.0), dft.SplinePoint(1.0, dft.constant(1.0), 0.0)],
    )
    nested_spline = Density(dft.spline(dft.SplineConfig(
        coordinate=Density("in_outer").build(),
        points=[dft.SplinePoint(0.0, inner, 0.0), dft.SplinePoint(1.0, inner, 0.0)],
    )))
    opt2 = caching.optimize(nested_spline + nested_spline).build()
    assert isinstance(opt2, dft.add)
    assert isinstance(opt2.left, dft.Reference)
    assert isinstance(opt2.left.definition, dft.cache)

    # 3. 2-point spline with dynamic DensityFunction point value is treated as expensive,
    #    and inner duplicated expensive nodes inside CodecStructs are cached
    dyn_spline = Density(dft.spline(dft.SplineConfig(
        coordinate=dft.add(n, n),
        points=[dft.SplinePoint(0.0, Density("dyn").build(), 0.0), dft.SplinePoint(1.0, dft.constant(1.0), 0.0)],
    )))
    opt3 = caching.optimize(dyn_spline + dyn_spline).build()
    assert isinstance(opt3, dft.add)
    assert isinstance(opt3.left, dft.Reference)
    assert isinstance(opt3.left.definition, dft.cache)
    inner_spline = opt3.left.definition.input
    assert isinstance(inner_spline, dft.spline)
    assert isinstance(inner_spline.spline.coordinate, dft.add)
    assert isinstance(inner_spline.spline.coordinate.left, dft.Reference)
