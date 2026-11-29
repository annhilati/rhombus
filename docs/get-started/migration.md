---
title: Migration
icon: lucide/database-arrow-up
---

<h6>As of Version 0.1.0-pre5</h6>

# Migration 

## I can't find *this* density function type

Rhombus organizes its standard library in a logical and expressive way which can mean that some density function types are hidden in macros where the name wouldn't neccesarily suggest it.
Some vanilla density functions also changed names in which cases Rhombus often goes with the newer one.
These cases are listed here:

Density Function Type                        | Where located
-------------------------------------------- | --------------------------------------------------------------------
`minecraft:cache_2d` (until 118)             | Present in `~.std.caching`
`minecraft:cache_all_in_cell` (until 118)    | Present in `~.std.caching`
`minecraft:cache_once` (until 118)           | Pre-118 Implementation of `~.std.caching.cache`
`minecraft:domain_warp` (from 125.1)         | Present in `~.std.coords` as `domain_shift`
`minecraft:end_islands` (until 113)          | Present in `~.std.noise`
`minecraft:flat_cache` (until 118)           | Present in `~.std.caching`, Pre-118 Implementation of `~.std.maps.flatten`
`minecraft:half_negative`                    | Present in `~.std.conditional`
`minecraft:interpolated` (until 125)         | Pre-125 Implementations of `~.std.caching.upscale`
`minecraft:invert` (until 111)               | Automatically used in exchange for `minecraft:reciprocal` in pre-111 versions
`minecraft:quarter_negative`                 | Present in `~.std.conditional`
`minecraft:reciprocal` (from 111)            | Present in `~.std.math`, Used by the `/` operator of the `Density` type
`minecraft:shifted_noise` (until 118)        | Pre-118 Implementation of `~.std.noise.noise`
`minecraft:slide` (until 10)                 | Not present and not planned
`minecraft:terrain_shaper_spline` (until 10) | Not present and not planned
`minecraft:weird_scaled_sampler` (until 104) | Present in `~.std.noise`
`minecraft:y_clamped_gradient` (until 125)   | Pre-113 Implementation of `~.std.coords.gradient`