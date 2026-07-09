"""Rigid-body rotational dynamics for the satellite attitude simulator."""

from __future__ import annotations

import numpy as np
from scipy.integrate import RK45
from scipy.integrate._ivp.ivp import OdeResult

from attitude_kinematics import normalize_quaternion, quaternion_derivative


def inertia_tensor(Ixx: float = 10.0, Iyy: float = 20.0, Izz: float = 15.0) -> np.ndarray:
    """Build a diagonal inertia tensor for the spacecraft body frame.

    Parameters
    ----------
    Ixx : float, optional
        Roll-axis moment of inertia in kg.m^2.
    Iyy : float, optional
        Pitch-axis moment of inertia in kg.m^2.
    Izz : float, optional
        Yaw-axis moment of inertia in kg.m^2.

    Returns
    -------
    numpy.ndarray
        ``3 x 3`` diagonal inertia tensor in kg.m^2.
    """

    return np.diag([Ixx, Iyy, Izz]).astype(float)


def euler_equations(t: float, state: np.ndarray, I: np.ndarray, torque_func) -> np.ndarray:
    """Evaluate the coupled quaternion and angular-rate dynamics.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector ``[q0, q1, q2, q3, wx, wy, wz]``.
    I : numpy.ndarray
        ``3 x 3`` body-frame inertia tensor in kg.m^2.
    torque_func : callable
        Callable of the form ``torque_func(t, state)`` returning total
        applied torque ``[Tx, Ty, Tz]`` in N.m.

    Returns
    -------
    numpy.ndarray
        State derivative vector in SI units.
    """

    q = normalize_quaternion(state[:4])
    omega = np.asarray(state[4:], dtype=float)
    torque = np.asarray(torque_func(t, np.concatenate([q, omega])), dtype=float)

    angular_momentum = I @ omega
    omega_dot = np.linalg.solve(I, torque - np.cross(omega, angular_momentum))
    q_dot = quaternion_derivative(q, omega)

    return np.concatenate([q_dot, omega_dot])


def run_simulation(
    t_span: tuple[float, float],
    initial_state: np.ndarray,
    I: np.ndarray,
    torque_func,
    dt: float = 0.1,
    sample_callback=None,
):
    """Integrate the spacecraft rotational dynamics over the requested interval.

    Parameters
    ----------
    t_span : tuple[float, float]
        Start and end time ``(t0, tf)`` in seconds.
    initial_state : numpy.ndarray
        Initial state vector ``[q0, q1, q2, q3, wx, wy, wz]``.
    I : numpy.ndarray
        ``3 x 3`` inertia tensor in kg.m^2.
    torque_func : callable
        Callable returning total applied torque in N.m.
    dt : float, optional
        Fixed output sample interval in seconds.

    Returns
    -------
    scipy.integrate._ivp.ivp.OdeResult
        Integration result with ``t`` and ``y`` histories.
    """

    t0, tf = t_span
    num_samples = int(np.round((tf - t0) / dt)) + 1
    t_eval = np.linspace(t0, tf, num_samples)

    initial_state = np.asarray(initial_state, dtype=float).copy()
    initial_state[:4] = normalize_quaternion(initial_state[:4])

    solver = RK45(
        fun=lambda t, y: euler_equations(t, y, I, torque_func),
        t0=t0,
        y0=initial_state,
        t_bound=tf,
        rtol=1e-8,
        atol=1e-10,
    )

    states = np.empty((initial_state.size, num_samples), dtype=float)
    states[:, 0] = initial_state
    if sample_callback is not None:
        sample_callback(float(t_eval[0]), initial_state.copy(), 0)

    sample_index = 1

    while solver.status == "running" and sample_index < num_samples:
        previous_t = solver.t
        solver.step()

        if solver.status == "failed":
            raise RuntimeError("Attitude simulation failed while integrating the dynamics.")

        dense_output = solver.dense_output()

        while sample_index < num_samples and t_eval[sample_index] <= solver.t + 1e-12:
            sample_t = float(t_eval[sample_index])
            if sample_t < previous_t - 1e-12:
                raise RuntimeError("Attitude simulation produced a non-monotonic time sample.")

            sample_state = np.asarray(dense_output(sample_t), dtype=float)
            sample_state[:4] = normalize_quaternion(sample_state[:4])
            states[:, sample_index] = sample_state

            if sample_callback is not None:
                sample_callback(sample_t, sample_state.copy(), sample_index)

            sample_index += 1

    if sample_index < num_samples:
        raise RuntimeError("Attitude simulation ended before all requested samples were produced.")

    result = OdeResult(t=t_eval, y=states, success=True, message="The solver successfully reached the end of the integration interval.")
    quaternion_history = result.y[:4, :]
    quaternion_norms = np.linalg.norm(quaternion_history, axis=0)
    result.y[:4, :] = quaternion_history / quaternion_norms
    return result
