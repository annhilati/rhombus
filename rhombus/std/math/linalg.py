"""Classes and functions for working with vectors and matrices.

Since density functions are definitions for scalar fields there are no direct applications for vectors.
Nevertheless they can come in handy for certain calculations.

The `DensityVector` and `DensityMatrix` types manage groups of density functions
and handle calculations with them under the hood.
"""

__all__ = [
    "DensityVector",
    "DensityVec2",
    "DensityVec3",
    "DensityVec4",
    "crossP",
    "dotP",
    "norm",
    "DensityMatrix",
    "DensityMat2",
    "DensityMat3",
    "DensityMat4",
    "transpose",
    "transform",
    "det",
]

from typing import Callable, Self, ClassVar, overload
import collections.abc

from rhombus.std.builtin import Density, AnyDensity
from rhombus.std import math


# ======// Vectors //============================================================================//


# TODO: Enable RhombusObject for all classes here
class DensityVector:
    """The **`DensityVector`** type represents a mathematical vector described by multiple density functions.
    
    **NOTE:** The first index is `0`, so the first value must be accessed via `vec[0]`, not through `vec[1]`.
    """
    values: tuple[Density, ...]
    _fixed_dims: ClassVar[int | None] = None

    @overload
    def __init__(self, i: collections.abc.Iterable[AnyDensity]): ...
    @overload
    def __init__(self, *v: AnyDensity): ...
    def __init__(self, *args): # don't take kwargs
        if len(args) == 1 and isinstance(args[0], collections.abc.Iterable) and not isinstance(args[0], (str, bytes)):
            raw_elements = args[0]
        else:
            raw_elements = args

        self.values = tuple(
            d if isinstance(d, Density) else Density(d) for d in raw_elements
        )

        if self._fixed_dims is not None and len(self.values) != self._fixed_dims:
            raise ValueError(
                f"{type(self).__name__} requires {self._fixed_dims} dimensions, got {len(self.values)}"
            )

    def named(self, identifier: str) -> Self:
        return type(self)(d.named(identifier + "_" + str(i)) for i, d in enumerate(self.values))

    @property
    def dims(self) -> int:
        return len(self)
    
    def __len__(self) -> int:
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def __getitem__(self, index: int) -> Density:
        return self.values[index]
    
    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(repr(d) for d in self.values)})"

    def map(self, f: Callable[[Density], Density]) -> Self:
        """Transforms each value of the vector separately."""
        return type(self)(f(d) for d in self.values)
    
    @classmethod
    def splat(cls, df: AnyDensity, dims: int | None = None) -> Self:
        """Creates a new vector that has equal values for all components."""
        if cls._fixed_dims is not None:
            if dims is not None and dims != cls._fixed_dims:
                raise ValueError(
                    f"{cls.__name__} has fixed dimension {cls._fixed_dims}, got dims={dims}"
                )
            target_dims = cls._fixed_dims
        else:
            target_dims = 3 if dims is None else dims
        d = df if isinstance(df, Density) else Density(df)
        return cls(d for _ in range(target_dims))
    

    # ======// Operations //=====================================================================//

    def __add__(self, other: DensityVector) -> Self:
        if not isinstance(other, DensityVector):
            raise TypeError("Can only add another vector to a vector.")
        if len(other) != len(self):
            raise ValueError(f"Other vector must have same number of dimensions ({len(self)})")
        return type(self)(self[i] + other[i] for i in range(len(self)))

    def __sub__(self, other: DensityVector) -> Self:
        if not isinstance(other, DensityVector):
            raise TypeError("Can only subtract another vector from a vector.")
        if len(other) != len(self):
            raise ValueError(f"Other vector must have same number of dimensions ({len(self)})")
        return type(self)(self[i] - other[i] for i in range(len(self)))

    def __mul__(self, other: AnyDensity) -> Self:
        return type(self)(self[i] * Density(other) for i in range(len(self)))

    def __rmul__(self, other: AnyDensity) -> Self:
        return self * other

    def __truediv__(self, other: AnyDensity) -> Self:
        return type(self)(self[i] / Density(other) for i in range(len(self)))

    def __neg__(self) -> Self:
        return type(self)(-self[i] for i in range(len(self)))

    def __matmul__(self, other: DensityVector) -> Density:
        return dotP(self, other)


class DensityVec2(DensityVector):
    """A 2-dimensional `DensityVector`."""
    _fixed_dims: ClassVar[int] = 2

    @overload
    def __init__(self, u: AnyDensity, v: AnyDensity): ...
    @overload
    def __init__(self, i: collections.abc.Iterable[AnyDensity]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @property
    def u(self) -> Density:
        return self.values[0]
        
    @property
    def v(self) -> Density:
        return self.values[1]


class DensityVec3(DensityVector):
    """A 3-dimensional `DensityVector`."""
    _fixed_dims: ClassVar[int] = 3

    @overload
    def __init__(self, x: AnyDensity, y: AnyDensity, z: AnyDensity): ...
    @overload
    def __init__(self, i: collections.abc.Iterable[AnyDensity]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @property
    def x(self) -> Density:
        return self.values[0]
    
    @property
    def y(self) -> Density:
        return self.values[1]
        
    @property
    def z(self) -> Density:
        return self.values[2]
        
    @property
    def xz(self) -> DensityVec2:
        return DensityVec2(self.values[0], self.values[2])


class DensityVec4(DensityVector):
    """A 4-dimensional `DensityVector`."""
    _fixed_dims: ClassVar[int] = 4

    @overload
    def __init__(self, x: AnyDensity, y: AnyDensity, z: AnyDensity, w: AnyDensity): ...
    @overload
    def __init__(self, i: collections.abc.Iterable[AnyDensity]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @property
    def x(self) -> Density:
        return self.values[0]

    @property
    def y(self) -> Density:
        return self.values[1]

    @property
    def z(self) -> Density:
        return self.values[2]

    @property
    def w(self) -> Density:
        return self.values[3]

    @property
    def xz(self) -> DensityVec2:
        return DensityVec2(self.values[0], self.values[2])

    @property
    def xyz(self) -> DensityVec3:
        return DensityVec3(self.values[0], self.values[1], self.values[2])
        
            

def dotP(vec1: DensityVector, vec2: DensityVector) -> Density:
    if vec1.dims != vec2.dims:
        raise ValueError(f"Both vectors must have same number of dimensions (not {vec1.dims} and {vec2.dims})")
    return math.sum(*(vec1[i] * vec2[i] for i in range(vec1.dims)))


def crossP(vec1: DensityVector, vec2: DensityVector) -> DensityVec3:
    if vec1.dims != 3 or vec2.dims != 3:
        raise ValueError(f"Cross product is only defined for 3 dimensions (not {vec1.dims} and {vec2.dims})")
    return DensityVec3(
        vec1[1] * vec2[2] - vec1[2] * vec2[1],
        vec1[2] * vec2[0] - vec1[0] * vec2[2],
        vec1[0] * vec2[1] - vec1[1] * vec2[0],
    )


def norm(vec: DensityVector) -> Density:
    return math.sqrt(math.sum(*[v ** 2 for v in vec.values]))


# ======// Matrices //===========================================================================//


class DensityMatrix:
    """The **`DensityMatrix`** type represents a mathematical matrix described by multiple density functions.
    
    **NOTE:** The first index is `0`, so the first row must be accessed via `mat[0]`, not through `mat[1]`.
    """
    rows: tuple[DensityVector, ...]
    _fixed_dims: ClassVar[int | None] = None
    _row_type: ClassVar[type[DensityVector]] = DensityVector

    @overload
    def __init__(self, rows: collections.abc.Iterable[DensityVector | collections.abc.Iterable[AnyDensity]]): ...
    @overload
    def __init__(self, *rows: DensityVector | collections.abc.Iterable[AnyDensity]): ...
    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], collections.abc.Iterable) and not isinstance(args[0], (str, bytes, DensityVector)):
            raw_rows = args[0]
        else:
            raw_rows = args

        row_cls = self._row_type
        rows = tuple(r if type(r) is row_cls else row_cls(r) for r in raw_rows)

        if rows:
            cols = len(rows[0])
            if any(len(r) != cols for r in rows):
                raise ValueError("All rows in a matrix must have the same length")

        self.rows = rows

        if self._fixed_dims is not None and self.shape != (self._fixed_dims, self._fixed_dims):
            raise ValueError(
                f"{type(self).__name__} requires shape ({self._fixed_dims}, {self._fixed_dims}), got {self.shape}"
            )

    @property
    def shape(self) -> tuple[int, int]:
        """rows x columns"""
        if not self.rows:
            return (0, 0)
        return (len(self.rows), len(self.rows[0]))
    
    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self):
        return iter(self.rows)
    
    def __getitem__(self, index: int | tuple[int, int]):
        if isinstance(index, tuple):
            i, j = index
            return self.rows[i][j]
        return self.rows[index]
    
    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(repr(r) for r in self.rows)})"

    @classmethod
    def identity(cls, dims: int | None = None) -> Self:
        """Creates an identity matrix."""
        if cls._fixed_dims is not None:
            if dims is not None and dims != cls._fixed_dims:
                raise ValueError(
                    f"{cls.__name__} has fixed dimension {cls._fixed_dims}, got dims={dims}"
                )
            n = cls._fixed_dims
        elif dims is None:
            raise ValueError("dims must be specified for generic DensityMatrix.identity()")
        else:
            n = dims
        return cls(
            (1 if i == j else 0 for j in range(n))
            for i in range(n)
        )
    
    def submatrix(self, i: int, j: int) -> DensityMatrix:
        nrows, ncols = self.shape
        if not (0 <= i < nrows and 0 <= j < ncols):
            raise ValueError(f"Cannot eliminate row {i} and column {j} when matrix has dimensions {nrows} and {ncols}")
        target_cls: type[DensityMatrix] = DensityMatrix
        if self._fixed_dims is not None and nrows == ncols:
            target_cls = _FIXED_MATRIX_BY_DIMS.get(nrows - 1, DensityMatrix)
        return target_cls(
            target_cls._row_type(self[ii][jj] for jj in range(ncols) if jj != j)
            for ii in range(nrows)
            if ii != i
        )


    # ======// Operations //=====================================================================//

    def __add__(self, other: DensityMatrix) -> Self:
        if not isinstance(other, DensityMatrix):
            raise TypeError("Can only add another matrix to a matrix.")
        if other.shape != self.shape:
            raise ValueError(f"Other matrix must have same dimensions ({self.shape})")
        return type(self)(
            self._row_type(self[i][j] + other[i][j] for j in range(self.shape[1]))
            for i in range(self.shape[0])
        )

    def __sub__(self, other: DensityMatrix) -> Self:
        if not isinstance(other, DensityMatrix):
            raise TypeError("Can only subtract another matrix from a matrix.")
        if other.shape != self.shape:
            raise ValueError(f"Other matrix must have same dimensions ({self.shape})")
        return type(self)(
            self._row_type(self[i][j] - other[i][j] for j in range(self.shape[1]))
            for i in range(self.shape[0])
        )

    def __mul__(self, other) -> Self:
        # Scalar multiplication
        if Density.is_any_density(other):
            return type(self)(
                self._row_type(self[i][j] * Density(other) for j in range(self.shape[1]))
                for i in range(self.shape[0])
            )
        # Matrix multiplication
        elif isinstance(other, DensityMatrix):
            return self.__matmul__(other)
        return NotImplemented

    def __rmul__(self, other) -> Self:
        if Density.is_any_density(other):
            return self * other
        return NotImplemented

    def __truediv__(self, other) -> Self:
        # Scalar division
        if Density.is_any_density(other):
            return type(self)(
                self._row_type(self[i][j] / Density(other) for j in range(self.shape[1]))
                for i in range(self.shape[0])
            )
        return NotImplemented

    def __neg__(self) -> Self:
        return type(self)(
            self._row_type(-self[i][j] for j in range(self.shape[1]))
            for i in range(self.shape[0])
        )

    @overload
    def __matmul__(self, other: DensityVector) -> DensityVector: ...
    @overload
    def __matmul__(self, other: DensityMatrix) -> DensityMatrix: ...
    def __matmul__(self, other: DensityMatrix | DensityVector) -> DensityMatrix | DensityVector:
        if isinstance(other, DensityVector):
            return transform(vec=other, mat=self)
        elif isinstance(other, DensityMatrix):
            if self.shape[1] != other.shape[0]:
                raise ValueError(
                    f"Cannot multiply matrix with shape {self.shape} and matrix with shape {other.shape}"
                )
            m, k = self.shape
            _, n = other.shape
            result_cls: type[DensityMatrix] = (
                type(self)
                if type(self) is type(other) and self.shape == other.shape
                else DensityMatrix
            )
            return result_cls(
                result_cls._row_type(
                    math.sum(*(self[i][p] * other[p][j] for p in range(k)))
                    for j in range(n)
                )
                for i in range(m)
            )
        else:
            raise TypeError(f"Cannot multiply matrix with {type(other).__name__}")


class DensityMat2(DensityMatrix):
    """A 2x2 `DensityMatrix`."""
    _fixed_dims: ClassVar[int] = 2
    _row_type: ClassVar[type[DensityVector]] = DensityVec2

    @overload
    def __init__(
        self,
        row0: DensityVec2 | collections.abc.Iterable[AnyDensity],
        row1: DensityVec2 | collections.abc.Iterable[AnyDensity],
    ): ...
    @overload
    def __init__(self, rows: collections.abc.Iterable[DensityVector | collections.abc.Iterable[AnyDensity]]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @overload
    def __getitem__(self, index: int) -> DensityVec2: ...
    @overload
    def __getitem__(self, index: tuple[int, int]) -> Density: ...
    def __getitem__(self, index: int | tuple[int, int]) -> DensityVec2 | Density:
        return super().__getitem__(index)

    @overload
    def __matmul__(self, other: DensityVec2) -> DensityVec2: ...
    @overload
    def __matmul__(self, other: DensityMat2) -> DensityMat2: ...
    @overload
    def __matmul__(self, other: DensityVector) -> DensityVec2: ...
    @overload
    def __matmul__(self, other: DensityMatrix) -> DensityMatrix: ...
    def __matmul__(self, other: DensityMatrix | DensityVector) -> DensityMatrix | DensityVector:
        return super().__matmul__(other)


class DensityMat3(DensityMatrix):
    """A 3x3 `DensityMatrix`."""
    _fixed_dims: ClassVar[int] = 3
    _row_type: ClassVar[type[DensityVector]] = DensityVec3

    @overload
    def __init__(
        self,
        row0: DensityVec3 | collections.abc.Iterable[AnyDensity],
        row1: DensityVec3 | collections.abc.Iterable[AnyDensity],
        row2: DensityVec3 | collections.abc.Iterable[AnyDensity],
    ): ...
    @overload
    def __init__(self, rows: collections.abc.Iterable[DensityVector | collections.abc.Iterable[AnyDensity]]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @overload
    def __getitem__(self, index: int) -> DensityVec3: ...
    @overload
    def __getitem__(self, index: tuple[int, int]) -> Density: ...
    def __getitem__(self, index: int | tuple[int, int]) -> DensityVec3 | Density:
        return super().__getitem__(index)

    @overload
    def __matmul__(self, other: DensityVec3) -> DensityVec3: ...
    @overload
    def __matmul__(self, other: DensityMat3) -> DensityMat3: ...
    @overload
    def __matmul__(self, other: DensityVector) -> DensityVec3: ...
    @overload
    def __matmul__(self, other: DensityMatrix) -> DensityMatrix: ...
    def __matmul__(self, other: DensityMatrix | DensityVector) -> DensityMatrix | DensityVector:
        return super().__matmul__(other)


class DensityMat4(DensityMatrix):
    """A 4x4 `DensityMatrix`."""
    _fixed_dims: ClassVar[int] = 4
    _row_type: ClassVar[type[DensityVector]] = DensityVec4

    @overload
    def __init__(
        self,
        row0: DensityVec4 | collections.abc.Iterable[AnyDensity],
        row1: DensityVec4 | collections.abc.Iterable[AnyDensity],
        row2: DensityVec4 | collections.abc.Iterable[AnyDensity],
        row3: DensityVec4 | collections.abc.Iterable[AnyDensity],
    ): ...
    @overload
    def __init__(self, rows: collections.abc.Iterable[DensityVector | collections.abc.Iterable[AnyDensity]]): ...
    def __init__(self, *args):
        super().__init__(*args)

    @overload
    def __getitem__(self, index: int) -> DensityVec4: ...
    @overload
    def __getitem__(self, index: tuple[int, int]) -> Density: ...
    def __getitem__(self, index: int | tuple[int, int]) -> DensityVec4 | Density:
        return super().__getitem__(index)

    @overload
    def __matmul__(self, other: DensityVec4) -> DensityVec4: ...
    @overload
    def __matmul__(self, other: DensityMat4) -> DensityMat4: ...
    @overload
    def __matmul__(self, other: DensityVector) -> DensityVec4: ...
    @overload
    def __matmul__(self, other: DensityMatrix) -> DensityMatrix: ...
    def __matmul__(self, other: DensityMatrix | DensityVector) -> DensityMatrix | DensityVector:
        return super().__matmul__(other)


_FIXED_MATRIX_BY_DIMS: dict[int, type[DensityMatrix]] = {
    2: DensityMat2,
    3: DensityMat3,
    4: DensityMat4,
}


@overload
def transform(vec: DensityVec2, mat: DensityMat2) -> DensityVec2: ...
@overload
def transform(vec: DensityVec3, mat: DensityMat3) -> DensityVec3: ...
@overload
def transform(vec: DensityVec4, mat: DensityMat4) -> DensityVec4: ...
@overload
def transform(vec: DensityVector, mat: DensityMat2) -> DensityVec2: ...
@overload
def transform(vec: DensityVector, mat: DensityMat3) -> DensityVec3: ...
@overload
def transform(vec: DensityVector, mat: DensityMat4) -> DensityVec4: ...
@overload
def transform(vec: DensityVector, mat: DensityMatrix) -> DensityVector: ...
def transform(vec: DensityVector, mat: DensityMatrix) -> DensityVector:
    """Transforms a vector with a matrix."""
    if mat.shape[1] != vec.dims:
        raise ValueError(
            f"Matrix columns ({mat.shape[1]}) must match vector dimensions ({vec.dims})"
        )
    return mat._row_type(
        math.sum(*(mat[i][j] * vec[j] for j in range(mat.shape[1])))
        for i in range(mat.shape[0])
    )


@overload
def transpose[M: DensityMatrix](mat: M) -> M: ...
def transpose(mat: DensityMatrix) -> DensityMatrix:
    """Transposes a matrix by swapping what rows and columns are."""
    nrows, ncols = mat.shape
    target_cls = type(mat) if mat._fixed_dims is not None else DensityMatrix
    return target_cls(
        target_cls._row_type(mat.rows[i][j] for i in range(nrows))
        for j in range(ncols)
    )
    
    
def det(mat: DensityMatrix) -> Density:
    """Calculates the determinant of a matrix."""
    nrows, ncols = mat.shape
    if nrows != ncols:
        raise ValueError("Can only calculate determinant for square matrices")
    
    if (n := nrows) == 1:
        return mat[0][0]
    elif n == 2:
        return mat[0][0] * mat[1][1] - mat[0][1] * mat[1][0]
    elif n == 3:
        return mat[0][0] * mat[1][1] * mat[2][2] + mat[0][1] * mat[1][2] * mat[2][0] + mat[0][2] * mat[1][0] * mat[2][1] - mat[2][0] * mat[1][1] * mat[0][2] - mat[2][1] * mat[1][2] * mat[0][0] - mat[2][2] * mat[1][0] * mat[0][1]
    elif n == 4:
        return mat[0][0] * det(mat.submatrix(0, 0)) - mat[0][1] * det(mat.submatrix(0, 1)) + mat[0][2] * det(mat.submatrix(0, 2)) - mat[0][3] * det(mat.submatrix(0, 3))
    else:
        raise NotImplementedError
