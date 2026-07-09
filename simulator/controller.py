"""Attitude control logic for the satellite attitude simulator."""

from __future__ import annotations

import numpy as np

from attitude_kinematics import normalize_quaternion, quaternion_conjugate, quaternion_multiply
from disturbance_torques import total_disturbance_torque


def pd_controller(
    q_current: np.ndarray,
    q_desired: np.ndarray,
    omega: np.ndarray,
    Kp: float | np.ndarray = 5.0,
    Kd: float | np.ndarray = 10.0,
) -> np.ndarray:
    """Compute a proportional-derivative attitude control torque.

    Parameters
    ----------
    q_current : numpy.ndarray
        Current attitude quaternion ``[q0, q1, q2, q3]``.
    q_desired : numpy.ndarray
        Desired attitude quaternion ``[q0, q1, q2, q3]``.
    omega : numpy.ndarray
        Current body angular velocity vector in rad/s.
    Kp : float or numpy.ndarray, optional
        Proportional gain in N.m per unit quaternion error.
    Kd : float or numpy.ndarray, optional
        Derivative gain in N.m.s/rad.

    Returns
    -------
    numpy.ndarray
        Control torque vector in N.m.
    """

    q_current = normalize_quaternion(q_current)
    q_desired = normalize_quaternion(q_desired)
    omega = np.asarray(omega, dtype=float)

    q_error = quaternion_multiply(q_desired, quaternion_conjugate(q_current))
    if q_error[0] < 0.0:
        q_error = -q_error

    q_error_vector = q_error[1:]
    return np.asarray(Kp, dtype=float) * q_error_vector - np.asarray(Kd, dtype=float) * omega


def saturate_torque(torque: np.ndarray, max_torque: float = 0.5) -> np.ndarray:
    """Apply actuator saturation limits to the requested control torque.

    Parameters
    ----------
    torque : numpy.ndarray
        Requested control torque vector in N.m.
    max_torque : float, optional
        Per-axis actuator saturation limit in N.m.

    Returns
    -------
    numpy.ndarray
        Saturated torque vector in N.m.
    """

    return np.clip(np.asarray(torque, dtype=float), -max_torque, max_torque)


def total_torque(
    t: float,
    state: np.ndarray,
    disturbance_params: dict,
    q_desired: np.ndarray,
    Kp: float | np.ndarray = 5.0,
    Kd: float | np.ndarray = 10.0,
) -> np.ndarray:
    """Compute the total applied torque from disturbance and control terms.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector ``[q0, q1, q2, q3, wx, wy, wz]``.
    disturbance_params : dict
        Dictionary of parameters for the disturbance torque models.
    q_desired : numpy.ndarray
        Desired attitude quaternion.
    Kp : float or numpy.ndarray, optional
        Proportional gain.
    Kd : float or numpy.ndarray, optional
        Derivative gain.

    Returns
    -------
    numpy.ndarray
        Total applied torque vector in N.m.
    """

    disturbance = total_disturbance_torque(t, state, disturbance_params)
    control = saturate_torque(pd_controller(state[:4], q_desired, state[4:], Kp, Kd))
    return disturbance + control