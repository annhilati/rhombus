---
title: Roadmap
icon: lucide/map
---

<h6>Last updated: 01.12.2026</h6>

# Roadmap

## ✅ Phase 0: Modeling

Phase 0 focusses on implementing all base functionality for constituting abstract syntax trees for density functions.

#### Base classes
- ✅ **RhombuASTNode**: Base class for all nodes of the abstract syntax tree with default recursive methods.
- ✅ **DensityFunction**: Base class for the nodes of the abstract syntax tree.
- ✅ **Datapack Resources**: Base class for resources that are provided by a datapack outside of a density function.
- ✅ **Subparameters**: Base class for groups of parameters that do not require a separate file.
- ✅ **AST Representation Type**: The `Density` class which is used to operate on composed density functions.

#### Content
- ✅ **Vanilla Coverage**: Modeling classes for the vanilla density function types and noise.

## ✅ Phase 1: Content

- ✅ **Mod Support**: Modeling classes for density function types and datapack resources from commonly used worldgen libraries.
- ✅ **Macro Infrastructure**: Decorators to help with creating macros.
- ✅ **Spline Generation**: Tools for generating spline configurations.
- ✅ **Field Validation**: Warn when values in fields of density functions are invalid.
- ✅ **Conditional Construction**: Interfaces for generating conditional density functions and enabling conditional Keywords.

## 🚧 Phase 2: Optimization

- 🚧 **Caching**: Ensure proper caching in complex scenarios.
- ✅ **Performance Evaluation**: Debug methods for quantifying performance costs.
- ❔ **AST Optimization**: Optimize the abstract syntax tree to cost less performance.
- 🚧 **Project Structuring**