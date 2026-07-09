"""Plotting and animation utilities for the satellite attitude simulator."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter

from attitude_kinematics import quaternion_to_dcm, quaternion_to_euler


def _as_time_major(array: np.ndarray) -> np.ndarray:
    """Convert either ``(N, 3)`` or ``(3, N)`` history arrays to ``(N, 3)``."""

    array = np.asarray(array, dtype=float)
    if array.ndim != 2:
        raise ValueError("History array must be two-dimensional.")
    if array.shape[1] == 3:
        return array
    if array.shape[0] == 3:
        return array.T
    raise ValueError("History array must have one dimension of length 3.")


def _euler_history(states: np.ndarray) -> np.ndarray:
    """Extract Euler angles for each state sample."""

    return np.array([quaternion_to_euler(states[:4, index]) for index in range(states.shape[1])], dtype=float)


def plot_euler_angles(t: np.ndarray, states: np.ndarray):
    """Plot roll, pitch, and yaw histories.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.

    Returns
    -------
    tuple
        Matplotlib ``(figure, axes)`` for further saving or display.
    """

    euler_deg = np.rad2deg(_euler_history(np.asarray(states, dtype=float)))
    labels = ["Roll", "Pitch", "Yaw"]
    colors = ["tab:red", "tab:blue", "tab:green"]

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    for axis, label, color, values in zip(axes, labels, colors, euler_deg.T):
        axis.plot(t, values, color=color, linewidth=1.8, label=label)
        axis.set_ylabel(f"{label} (deg)")
        axis.grid(True, linestyle="--", alpha=0.5)
        axis.legend(loc="upper right")

    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Satellite Euler Angles")
    fig.tight_layout()
    return fig, axes


def plot_quaternion(t: np.ndarray, states: np.ndarray):
    """Plot quaternion components and norm over time.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.

    Returns
    -------
    tuple
        Matplotlib ``(figure, axes)`` for further saving or display.
    """

    quaternion_history = np.asarray(states[:4, :], dtype=float)
    labels = ["q0", "q1", "q2", "q3"]
    colors = ["tab:purple", "tab:orange", "tab:cyan", "tab:brown"]

    fig, axes = plt.subplots(5, 1, figsize=(10, 12), sharex=True)
    for axis, label, color, values in zip(axes[:4], labels, colors, quaternion_history):
        axis.plot(t, values, color=color, linewidth=1.6, label=label)
        axis.set_ylabel(label)
        axis.grid(True, linestyle="--", alpha=0.5)
        axis.legend(loc="upper right")

    quaternion_norm = np.linalg.norm(quaternion_history, axis=0)
    axes[4].plot(t, quaternion_norm, color="black", linewidth=1.6, label="|q|")
    axes[4].axhline(1.0, color="tab:red", linestyle="--", linewidth=1.2, label="Unit norm")
    axes[4].set_ylabel("|q|")
    axes[4].set_xlabel("Time (s)")
    axes[4].grid(True, linestyle="--", alpha=0.5)
    axes[4].legend(loc="upper right")

    fig.suptitle("Quaternion State History")
    fig.tight_layout()
    return fig, axes


def plot_angular_velocity(t: np.ndarray, states: np.ndarray):
    """Plot body angular velocity components over time.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.

    Returns
    -------
    tuple
        Matplotlib ``(figure, axes)`` for further saving or display.
    """

    omega = np.asarray(states[4:, :], dtype=float)
    labels = [r"$\omega_x$", r"$\omega_y$", r"$\omega_z$"]
    colors = ["tab:red", "tab:blue", "tab:green"]

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    for axis, label, color, values in zip(axes, labels, colors, omega):
        axis.plot(t, values, color=color, linewidth=1.8, label=label)
        axis.set_ylabel(f"{label} (rad/s)")
        axis.grid(True, linestyle="--", alpha=0.5)
        axis.legend(loc="upper right")

    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Body Angular Velocity")
    fig.tight_layout()
    return fig, axes


def plot_control_torque(t: np.ndarray, torques: np.ndarray):
    """Plot control torque components over time.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    torques : numpy.ndarray
        Control torque history with shape ``(N, 3)`` or ``(3, N)`` in N.m.

    Returns
    -------
    tuple
        Matplotlib ``(figure, axes)`` for further saving or display.
    """

    torque_history = _as_time_major(torques)
    labels = ["Tx", "Ty", "Tz"]
    colors = ["tab:red", "tab:blue", "tab:green"]

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    for axis, label, color, values in zip(axes, labels, colors, torque_history.T):
        axis.plot(t, values, color=color, linewidth=1.8, label=label)
        axis.set_ylabel(f"{label} (N.m)")
        axis.grid(True, linestyle="--", alpha=0.5)
        axis.legend(loc="upper right")

    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Control Torque History")
    fig.tight_layout()
    return fig, axes


def animate_attitude(t: np.ndarray, states: np.ndarray, filename: str = "attitude_animation.gif") -> Path:
    """Animate the spacecraft body axes and save the result as a GIF.

    Parameters
    ----------
    t : numpy.ndarray
        Time history in seconds.
    states : numpy.ndarray
        State history with shape ``(7, N)``.
    filename : str, optional
        Output GIF file path.

    Returns
    -------
    pathlib.Path
        Path to the saved GIF animation.
    """

    states = np.asarray(states, dtype=float)
    output_path = Path(filename)
    frame_step = max(1, len(t) // 300)
    frame_indices = list(range(0, len(t), frame_step))
    if frame_indices[-1] != len(t) - 1:
        frame_indices.append(len(t) - 1)

    fig = plt.figure(figsize=(8, 8))
    ax = fig.add_subplot(111, projection="3d")
    earth_u = np.linspace(0.0, 2.0 * np.pi, 36)
    earth_v = np.linspace(0.0, np.pi, 18)
    earth_x = 0.35 * np.outer(np.cos(earth_u), np.sin(earth_v))
    earth_y = 0.35 * np.outer(np.sin(earth_u), np.sin(earth_v))
    earth_z = 0.35 * np.outer(np.ones_like(earth_u), np.cos(earth_v))

    def configure_axes() -> None:
        ax.set_xlim(-1.2, 1.2)
        ax.set_ylim(-1.2, 1.2)
        ax.set_zlim(-1.2, 1.2)
        ax.set_box_aspect((1.0, 1.0, 1.0))
        ax.set_xlabel("Inertial X")
        ax.set_ylabel("Inertial Y")
        ax.set_zlabel("Inertial Z")
        ax.set_title("Satellite Attitude Animation")

    def update(frame_number: int):
        ax.cla()
        configure_axes()
        ax.plot_wireframe(earth_x, earth_y, earth_z, color="gray", linewidth=0.5, alpha=0.35)

        state_index = frame_indices[frame_number]
        dcm = quaternion_to_dcm(states[:4, state_index])
        body_axes = dcm @ np.eye(3)
        colors = ["red", "blue", "green"]
        labels = ["Body X", "Body Y", "Body Z"]

        for vector, color, label in zip(body_axes.T, colors, labels):
            ax.quiver(0.0, 0.0, 0.0, vector[0], vector[1], vector[2], color=color, linewidth=2.5, label=label)

        ax.legend(loc="upper left")
        ax.text2D(0.02, 0.95, f"t = {t[state_index]:.1f} s", transform=ax.transAxes)
        return []

    configure_axes()
    animation = FuncAnimation(fig, update, frames=len(frame_indices), interval=50, blit=False)
    animation.save(output_path, writer=PillowWriter(fps=20))
    plt.close(fig)
    return output_path