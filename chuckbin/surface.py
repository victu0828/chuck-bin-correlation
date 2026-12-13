"""
Chuck surface from sparse height points.

Two steps, kept apart on purpose:
  1. A plane (z = z0 + tx*x + ty*y) by least squares. This is the part a three-point
     leveling mechanism can correct, so it is reported separately.
  2. A smooth surface through the points (thin-plate spline). Height and local slope are
     read from it at any position. Slope is the magnitude of the gradient, in um/mm,
     which is the same as mrad.

A reconstructed surface is only as good as the sampling: between points it is an
interpolation, and outside the outermost points it is an extrapolation. Both are marked
so the analysis can say how much of the wafer the measurement actually covers.
"""

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import ConvexHull, Delaunay, cKDTree


@dataclass
class Plane:
    z0: float
    tx: float   # um per mm along x
    ty: float   # um per mm along y

    def __call__(self, x, y):
        return self.z0 + self.tx * x + self.ty * y

    @property
    def tilt_mrad(self):
        return float(np.hypot(self.tx, self.ty))


def fit_plane(x, y, z):
    A = np.column_stack([np.ones_like(x), x, y])
    (z0, tx, ty), *_ = np.linalg.lstsq(A, z, rcond=None)
    return Plane(float(z0), float(tx), float(ty))


class Surface:
    def __init__(self, x, y, z, smoothing=None):
        self.x, self.y, self.z = (np.asarray(v, float) for v in (x, y, z))
        self.plane = fit_plane(self.x, self.y, self.z)
        pts = np.column_stack([self.x, self.y])
        # Light smoothing, scaled to the number of points, keeps measurement noise from
        # being turned into slope; set smoothing=0 to pass exactly through every point.
        s = 0.1 * len(pts) if smoothing is None else smoothing
        self._rbf = RBFInterpolator(pts, self.z, kernel="thin_plate_spline", smoothing=s)
        self._hull = Delaunay(pts[ConvexHull(pts).vertices])
        self._tree = cKDTree(pts)

    def height(self, x, y):
        q = np.column_stack([np.ravel(x), np.ravel(y)])
        return self._rbf(q).reshape(np.shape(x))

    def distortion(self, x, y):
        """Height minus the fitted plane: the part leveling cannot remove."""
        return self.height(x, y) - self.plane(np.asarray(x), np.asarray(y))

    def gradient(self, x, y, h=0.5):
        x, y = np.asarray(x, float), np.asarray(y, float)
        gx = (self.height(x + h, y) - self.height(x - h, y)) / (2 * h)
        gy = (self.height(x, y + h) - self.height(x, y - h)) / (2 * h)
        return gx, gy

    def slope(self, x, y):
        gx, gy = self.gradient(x, y)
        return np.hypot(gx, gy)

    def local_slope(self, x, y):
        """Slope of the distortion only (plane removed): shape that leveling cannot fix."""
        gx, gy = self.gradient(x, y)
        return np.hypot(gx - self.plane.tx, gy - self.plane.ty)

    def inside_coverage(self, x, y):
        """True where (x, y) lies inside the convex hull of the measured points."""
        q = np.column_stack([np.ravel(x), np.ravel(y)])
        return (self._hull.find_simplex(q) >= 0).reshape(np.shape(x))

    def nearest_point_mm(self, x, y):
        q = np.column_stack([np.ravel(x), np.ravel(y)])
        d, _ = self._tree.query(q)
        return d.reshape(np.shape(x))
