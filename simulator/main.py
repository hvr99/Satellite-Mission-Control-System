"""Entry point for the satellite attitude simulator project."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from attitude_kinematics import euler_to_quaternion
from controller import pd_controller, saturate_torque, total_torque
from dynamics_model import inertia_tensor, run_simulation
from telemetry_logger import RealtimeTelemetryPublisher, log_telemetry, print_summary
from visualizer import animate_attitude, plot_angular_velocity, plot_control_torque, plot_euler_angles, plot_quaternion


def build_disturbance_parameters(I: np.ndarray) -> dict:
    """Build the default environment and spacecraft disturbance parameters."""

    return {
        "I": I,
        "mu": 3.986e14,
        "r_orbit": 6.771e6,
        "Cd": 2.2,
        "A": 0.15,
        "rho": 1.0e-12,
        "v": 7.6e3,
        "P_srp": 4.56e-6,
        "A_solar": 0.3,
        "r_cp": np.array([0.0, 0.08, 0.02], dtype=float),
        "m_residual": np.array([0.05, -0.02, 0.03], dtype=float),
        "B_field": np.array([2.0e-5, -1.0e-5, 3.0e-5], dtype=float),
    }


def compute_control_torque_history(
    t: np.ndarray,
    states: np.ndarray,
    q_desired: np.ndarray,
    Kp: float,
    Kd: float,
) -> np.ndarray:
    """Evaluate the control torque at every saved time sample."""

    return np.array(
        [
            saturate_torque(pd_controller(states[:4, index], q_desired, states[4:, index], Kp, Kd))
            for index, _ in enumerate(t)
        ],
        dtype=float,
    )


def save_figure(fig, path: Path) -> None:
    """Save a matplotlib figure to disk and close it."""

    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    """Run the end-to-end satellite attitude simulation workflow."""

    output_dir = Path(__file__).resolve().parent

    t_span = (0.0, 300.0)
    dt = 0.1
    Kp = 5.0
    Kd = 10.0
    I = inertia_tensor(10.0, 20.0, 15.0)

    q0_init = euler_to_quaternion(roll=0.1, pitch=0.05, yaw=0.0)
    omega0 = np.array([0.01, -0.005, 0.002], dtype=float)
    q_desired = euler_to_quaternion(0.0, 0.0, 0.0)
    initial_state = np.concatenate([q0_init, omega0])

    disturbance_params = build_disturbance_parameters(I)

    torque_func = lambda t, state: total_torque(t, state, disturbance_params, q_desired, Kp, Kd)

    try:
        with RealtimeTelemetryPublisher(duration_seconds=t_span[1] - t_span[0], publish_interval=dt) as publisher:
            results = run_simulation(t_span, initial_state, I, torque_func, dt=dt, sample_callback=publisher.publish_sample)
        print(f"Published telemetry packets: {publisher.sent_count}")
    except OSError as error:
        print(f"Telemetry WebSocket streaming skipped: {error}")
        results = run_simulation(t_span, initial_state, I, torque_func, dt=dt)

    control_torques = compute_control_torque_history(results.t, results.y, q_desired, Kp, Kd)

    euler_figure, _ = plot_euler_angles(results.t, results.y)
    quaternion_figure, _ = plot_quaternion(results.t, results.y)
    angular_velocity_figure, _ = plot_angular_velocity(results.t, results.y)
    control_torque_figure, _ = plot_control_torque(results.t, control_torques)

    save_figure(euler_figure, output_dir / "euler_angles.png")
    save_figure(quaternion_figure, output_dir / "quaternion_history.png")
    save_figure(angular_velocity_figure, output_dir / "angular_velocity.png")
    save_figure(control_torque_figure, output_dir / "control_torque.png")

    animate_attitude(results.t, results.y, filename=str(output_dir / "attitude_animation.gif"))
    log_telemetry(results.t, results.y, control_torques, filename=str(output_dir / "telemetry.csv"))
    print_summary(results.t, results.y)

    print("Generated files:")
    print(f"  - {output_dir / 'telemetry.csv'}")
    print(f"  - {output_dir / 'attitude_animation.gif'}")
    print(f"  - {output_dir / 'euler_angles.png'}")
    print(f"  - {output_dir / 'quaternion_history.png'}")
    print(f"  - {output_dir / 'angular_velocity.png'}")
    print(f"  - {output_dir / 'control_torque.png'}")


if __name__ == "__main__":
    main()
