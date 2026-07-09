"""Environmental disturbance torque models for a low Earth orbit satellite."""

from __future__ import annotations

import numpy as np

from attitude_kinematics import quaternion_to_dcm
from dynamics_model import inertia_tensor


def _body_frame_vector(
    state: np.ndarray,
    inertial_vector: np.ndarray,
    normalize: bool = False,
) -> np.ndarray:
    """Rotate an inertial-frame vector into the body frame."""

    dcm_body_to_inertial = quaternion_to_dcm(state[:4])
    inertial_vector = np.asarray(inertial_vector, dtype=float)
    if normalize:
        inertial_vector = inertial_vector / np.linalg.norm(inertial_vector)
    return dcm_body_to_inertial.T @ inertial_vector


def gravity_gradient_torque(
    t: float,
    state: np.ndarray,
    I: np.ndarray,
    mu: float = 3.986e14,
    r_orbit: float = 6.771e6,
) -> np.ndarray:
    """Compute gravity-gradient torque.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector containing quaternion and angular velocity.
    I : numpy.ndarray
        ``3 x 3`` inertia tensor in kg.m^2.
    mu : float, optional
        Earth's gravitational parameter in m^3/s^2.
    r_orbit : float, optional
        Orbital radius in meters.

    Returns
    -------
    numpy.ndarray
        Gravity-gradient torque vector in N.m.
    """

    del t
    nadir_direction_inertial = np.array([1.0, 0.0, 0.0], dtype=float)
    r_hat_body = _body_frame_vector(state, nadir_direction_inertial, normalize=True)
    return (3.0 * mu / (r_orbit**3)) * np.cross(r_hat_body, I @ r_hat_body)


def aerodynamic_torque(
    t: float,
    state: np.ndarray,
    Cd: float = 2.2,
    A: float = 0.15,
    rho: float = 1.0e-12,
    v: float = 7.6e3,
) -> np.ndarray:
    """Compute aerodynamic drag torque for a small LEO satellite.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector containing quaternion and angular velocity.
    Cd : float, optional
        Drag coefficient.
    A : float, optional
        Effective cross-sectional area in m^2.
    rho : float, optional
        Atmospheric density in kg/m^3.
    v : float, optional
        Orbital velocity magnitude in m/s.

    Returns
    -------
    numpy.ndarray
        Aerodynamic drag torque vector in N.m.
    """

    del t
    velocity_direction_inertial = np.array([0.0, 1.0, 0.0], dtype=float)
    drag_direction_body = _body_frame_vector(state, -velocity_direction_inertial, normalize=True)
    force_magnitude = 0.5 * rho * Cd * A * v**2
    center_of_pressure = np.array([0.05, -0.02, 0.01], dtype=float)
    drag_force_body = force_magnitude * drag_direction_body
    return np.cross(center_of_pressure, drag_force_body)


def solar_radiation_torque(
    t: float,
    state: np.ndarray,
    P_srp: float = 4.56e-6,
    A_solar: float = 0.3,
    r_cp: np.ndarray | None = None,
) -> np.ndarray:
    """Compute solar radiation pressure torque.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector containing quaternion and angular velocity.
    P_srp : float, optional
        Solar radiation pressure in N/m^2.
    A_solar : float, optional
        Solar exposed area in m^2.
    r_cp : numpy.ndarray, optional
        Center of pressure offset vector in meters.

    Returns
    -------
    numpy.ndarray
        Solar radiation torque vector in N.m.
    """

    del t
    if r_cp is None:
        r_cp = np.array([0.0, 0.08, 0.02], dtype=float)
    sun_direction_inertial = np.array([1.0, 0.2, 0.1], dtype=float)
    sun_direction_body = _body_frame_vector(state, sun_direction_inertial, normalize=True)
    radiation_force_body = P_srp * A_solar * sun_direction_body
    return np.cross(np.asarray(r_cp, dtype=float), radiation_force_body)


def magnetic_torque(
    t: float,
    state: np.ndarray,
    m_residual: np.ndarray | None = None,
    B_field: np.ndarray | None = None,
) -> np.ndarray:
    """Compute residual magnetic dipole torque.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector containing quaternion and angular velocity.
    m_residual : numpy.ndarray, optional
        Residual magnetic dipole vector in A.m^2.
    B_field : numpy.ndarray, optional
        Local magnetic field vector in tesla.

    Returns
    -------
    numpy.ndarray
        Magnetic disturbance torque vector in N.m.
    """

    del t
    if m_residual is None:
        m_residual = np.array([0.05, -0.02, 0.03], dtype=float)
    if B_field is None:
        B_field = np.array([2.0e-5, -1.0e-5, 3.0e-5], dtype=float)
    magnetic_field_body = _body_frame_vector(state, B_field, normalize=False)
    return np.cross(np.asarray(m_residual, dtype=float), magnetic_field_body)


def total_disturbance_torque(t: float, state: np.ndarray, params: dict) -> np.ndarray:
    """Sum all modeled environmental disturbance torques.

    Parameters
    ----------
    t : float
        Simulation time in seconds.
    state : numpy.ndarray
        State vector containing quaternion and angular velocity.
    params : dict
        Dictionary of spacecraft and environment parameters.

    Returns
    -------
    numpy.ndarray
        Net disturbance torque vector in N.m.
    """

    I = np.asarray(params.get("I", inertia_tensor()), dtype=float)

    components = np.vstack(
        [
            gravity_gradient_torque(
                t,
                state,
                I=I,
                mu=params.get("mu", 3.986e14),
                r_orbit=params.get("r_orbit", 6.771e6),
            ),
            aerodynamic_torque(
                t,
                state,
                Cd=params.get("Cd", 2.2),
                A=params.get("A", 0.15),
                rho=params.get("rho", 1.0e-12),
                v=params.get("v", 7.6e3),
            ),
            solar_radiation_torque(
                t,
                state,
                P_srp=params.get("P_srp", 4.56e-6),
                A_solar=params.get("A_solar", 0.3),
                r_cp=np.asarray(params.get("r_cp", [0.0, 0.08, 0.02]), dtype=float),
            ),
            magnetic_torque(
                t,
                state,
                m_residual=np.asarray(params.get("m_residual", [0.05, -0.02, 0.03]), dtype=float),
                B_field=np.asarray(params.get("B_field", [2.0e-5, -1.0e-5, 3.0e-5]), dtype=float),
            ),
        ]
    )

    return np.sum(components, axis=0)