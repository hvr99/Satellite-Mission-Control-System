"""Attitude kinematics utilities for the satellite attitude simulator."""

from __future__ import annotations

import numpy as np


EPSILON = 1e-12


def normalize_quaternion(q: np.ndarray) -> np.ndarray:
    """Normalize a quaternion to unit length.

    Parameters
    ----------
    q : numpy.ndarray
        Quaternion in scalar-first form ``[q0, q1, q2, q3]``.

    Returns
    -------
    numpy.ndarray
        Unit quaternion in scalar-first form.
    """

    q = np.asarray(q, dtype=float)
    norm = np.linalg.norm(q)
    if norm < EPSILON:
        raise ValueError("Quaternion norm is too small to normalize.")
    return q / norm


def euler_to_dcm(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """Convert ZYX Euler angles to a direction cosine matrix.

    Parameters
    ----------
    roll : float
        Roll angle ``phi`` in radians.
    pitch : float
        Pitch angle ``theta`` in radians.
    yaw : float
        Yaw angle ``psi`` in radians.

    Returns
    -------
    numpy.ndarray
        ``3 x 3`` direction cosine matrix using
        ``R = Rz(yaw) @ Ry(pitch) @ Rx(roll)``.
    """

    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)

    return np.array(
        [
            [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr],
        ],
        dtype=float,
    )


def euler_to_quaternion(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """Convert Euler angles to a unit quaternion.

    Parameters
    ----------
    roll : float
        Roll angle in radians.
    pitch : float
        Pitch angle in radians.
    yaw : float
        Yaw angle in radians.

    Returns
    -------
    numpy.ndarray
        Unit quaternion ``[q0, q1, q2, q3]`` in scalar-first form.
    """

    half_roll = 0.5 * roll
    half_pitch = 0.5 * pitch
    half_yaw = 0.5 * yaw

    cr, sr = np.cos(half_roll), np.sin(half_roll)
    cp, sp = np.cos(half_pitch), np.sin(half_pitch)
    cy, sy = np.cos(half_yaw), np.sin(half_yaw)

    quaternion = np.array(
        [
            cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
        ],
        dtype=float,
    )
    return normalize_quaternion(quaternion)


def quaternion_to_dcm(q: np.ndarray) -> np.ndarray:
    """Convert a quaternion to a direction cosine matrix.

    Parameters
    ----------
    q : numpy.ndarray
        Quaternion ``[q0, q1, q2, q3]`` in scalar-first form.

    Returns
    -------
    numpy.ndarray
        ``3 x 3`` direction cosine matrix corresponding to the quaternion.
    """

    q0, q1, q2, q3 = normalize_quaternion(q)

    return np.array(
        [
            [1.0 - 2.0 * (q2**2 + q3**2), 2.0 * (q1 * q2 - q0 * q3), 2.0 * (q1 * q3 + q0 * q2)],
            [2.0 * (q1 * q2 + q0 * q3), 1.0 - 2.0 * (q1**2 + q3**2), 2.0 * (q2 * q3 - q0 * q1)],
            [2.0 * (q1 * q3 - q0 * q2), 2.0 * (q2 * q3 + q0 * q1), 1.0 - 2.0 * (q1**2 + q2**2)],
        ],
        dtype=float,
    )


def quaternion_to_euler(q: np.ndarray) -> np.ndarray:
    """Convert a quaternion to ZYX Euler angles.

    Parameters
    ----------
    q : numpy.ndarray
        Quaternion ``[q0, q1, q2, q3]`` in scalar-first form.

    Returns
    -------
    numpy.ndarray
        Euler angles ``[roll, pitch, yaw]`` in radians.
    """

    q0, q1, q2, q3 = normalize_quaternion(q)

    sinr_cosp = 2.0 * (q0 * q1 + q2 * q3)
    cosr_cosp = 1.0 - 2.0 * (q1**2 + q2**2)
    roll = np.arctan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (q0 * q2 - q3 * q1)
    if np.abs(sinp) >= 1.0:
        pitch = np.sign(sinp) * (np.pi / 2.0)
    else:
        pitch = np.arcsin(sinp)

    siny_cosp = 2.0 * (q0 * q3 + q1 * q2)
    cosy_cosp = 1.0 - 2.0 * (q2**2 + q3**2)
    yaw = np.arctan2(siny_cosp, cosy_cosp)

    return np.array([roll, pitch, yaw], dtype=float)


def quaternion_multiply(q1: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Compute the Hamilton product of two quaternions.

    Parameters
    ----------
    q1 : numpy.ndarray
        First quaternion in scalar-first form.
    q2 : numpy.ndarray
        Second quaternion in scalar-first form.

    Returns
    -------
    numpy.ndarray
        Product quaternion ``q1 * q2`` in scalar-first form.
    """

    a0, a1, a2, a3 = np.asarray(q1, dtype=float)
    b0, b1, b2, b3 = np.asarray(q2, dtype=float)

    return np.array(
        [
            a0 * b0 - a1 * b1 - a2 * b2 - a3 * b3,
            a0 * b1 + a1 * b0 + a2 * b3 - a3 * b2,
            a0 * b2 - a1 * b3 + a2 * b0 + a3 * b1,
            a0 * b3 + a1 * b2 - a2 * b1 + a3 * b0,
        ],
        dtype=float,
    )


def quaternion_conjugate(q: np.ndarray) -> np.ndarray:
    """Return the quaternion conjugate.

    Parameters
    ----------
    q : numpy.ndarray
        Quaternion in scalar-first form.

    Returns
    -------
    numpy.ndarray
        Quaternion conjugate in scalar-first form.
    """

    q = np.asarray(q, dtype=float)
    return np.array([q[0], -q[1], -q[2], -q[3]], dtype=float)


def quaternion_derivative(q: np.ndarray, omega: np.ndarray) -> np.ndarray:
    """Compute the quaternion time derivative from body angular velocity.

    Parameters
    ----------
    q : numpy.ndarray
        Current quaternion ``[q0, q1, q2, q3]``.
    omega : numpy.ndarray
        Body angular velocity vector ``[wx, wy, wz]`` in rad/s.

    Returns
    -------
    numpy.ndarray
        Quaternion derivative ``dq/dt`` in ``1/s``.
    """

    q0, q1, q2, q3 = normalize_quaternion(q)
    wx, wy, wz = np.asarray(omega, dtype=float)

    xi_matrix = np.array(
        [
            [-q1, -q2, -q3],
            [q0, -q3, q2],
            [q3, q0, -q1],
            [-q2, q1, q0],
        ],
        dtype=float,
    )
    return 0.5 * xi_matrix @ np.array([wx, wy, wz], dtype=float)


def dcm_to_euler(R: np.ndarray) -> np.ndarray:
    """Extract ZYX Euler angles from a direction cosine matrix.

    Parameters
    ----------
    R : numpy.ndarray
        ``3 x 3`` direction cosine matrix.

    Returns
    -------
    numpy.ndarray
        Euler angles ``[roll, pitch, yaw]`` in radians.
    """

    R = np.asarray(R, dtype=float)
    sin_pitch = np.clip(-R[2, 0], -1.0, 1.0)
    pitch = np.arcsin(sin_pitch)

    if np.isclose(np.abs(sin_pitch), 1.0, atol=1e-9):
        roll = 0.0
        yaw = np.arctan2(-R[0, 1], R[1, 1])
    else:
        roll = np.arctan2(R[2, 1], R[2, 2])
        yaw = np.arctan2(R[1, 0], R[0, 0])

    return np.array([roll, pitch, yaw], dtype=float)
