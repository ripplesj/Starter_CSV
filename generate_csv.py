"""Generate a time-vs-flow-rate CSV with a configurable ramp-and-hold profile."""

import csv
import math

# ── Configuration ─────────────────────────────────────
SAMPLE_FREQ_HZ           = 10      # samples per second
START_FLOW_GPM           = 0.0     # starting flow rate (GPM)
MAX_FLOW_GPM             = 85.0    # peak flow rate (GPM)
UP_RAMP_RATE_GPM_PER_S   = 2.0    # ramp rate on the way up (GPM/s)
DOWN_RAMP_RATE_GPM_PER_S = 2.0    # ramp rate on the way down (GPM/s)
HOLD_DURATION_S          = 10.0   # seconds to hold at each step
HOLD_AT_MAX              = True   # hold at MAX_FLOW_GPM before ramping down

# Up hold points: set HOLD_POINTS_GPM to a list of specific GPM values to stop at,
# or leave as None to auto-generate stops every HOLD_INTERVAL_GPM.
HOLD_POINTS_GPM   = None   # e.g. [15.0, 30.0, 55.0, 75.0] — overrides interval
HOLD_INTERVAL_GPM = 10.0   # used only when HOLD_POINTS_GPM is None

# Down hold points: set to a list of GPM values to hold at on the way down,
# or leave as None for a straight linear ramp with no holds.
DOWN_HOLD_POINTS_GPM  = [5.0]   # e.g. [60.0, 30.0, 10.0]
DOWN_HOLD_DURATION_S  = 10.0   # seconds to hold at each down-ramp step

VERSION     = "v1"
OUTPUT_FILE = f"flow_profile_{VERSION}.csv"
SHOW_PLOT   = True   # display a plot of the profile after generating
SAVE_PLOT   = False  # save the plot as a PNG alongside the CSV
# ──────────────────────────────────────────────────────


def resolve_hold_points() -> list[float]:
    """Return sorted hold points strictly between START_FLOW_GPM and MAX_FLOW_GPM."""
    if HOLD_POINTS_GPM is not None:
        pts = sorted(float(v) for v in HOLD_POINTS_GPM)
    else:
        pts = []
        v = HOLD_INTERVAL_GPM
        while v < MAX_FLOW_GPM - 1e-9:
            pts.append(v)
            v += HOLD_INTERVAL_GPM
    return [v for v in pts if START_FLOW_GPM + 1e-9 < v < MAX_FLOW_GPM - 1e-9]


def build_waypoints() -> list[tuple[float, float]]:
    """Build (time, flow) control points defining the flow profile shape."""
    t = 0.0
    flow = START_FLOW_GPM
    pts: list[tuple[float, float]] = [(t, flow)]

    for hold_target in resolve_hold_points():
        t += (hold_target - flow) / UP_RAMP_RATE_GPM_PER_S
        pts.append((t, hold_target))
        t += HOLD_DURATION_S
        pts.append((t, hold_target))
        flow = hold_target

    # Final ramp to MAX_FLOW_GPM (may be zero-length if already there)
    if flow < MAX_FLOW_GPM - 1e-9:
        t += (MAX_FLOW_GPM - flow) / UP_RAMP_RATE_GPM_PER_S
        pts.append((t, MAX_FLOW_GPM))
        flow = MAX_FLOW_GPM

    if HOLD_AT_MAX:
        t += HOLD_DURATION_S
        pts.append((t, MAX_FLOW_GPM))

    # Down ramp with optional holds
    down_holds = sorted(
        (float(v) for v in DOWN_HOLD_POINTS_GPM
         if START_FLOW_GPM + 1e-9 < float(v) < flow - 1e-9),
        reverse=True,
    ) if DOWN_HOLD_POINTS_GPM is not None else []

    for hold_target in down_holds:
        t += (flow - hold_target) / DOWN_RAMP_RATE_GPM_PER_S
        pts.append((t, hold_target))
        t += DOWN_HOLD_DURATION_S
        pts.append((t, hold_target))
        flow = hold_target

    t += (flow - START_FLOW_GPM) / DOWN_RAMP_RATE_GPM_PER_S
    pts.append((t, START_FLOW_GPM))

    return pts


def sample_profile(waypoints: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Interpolate waypoints at SAMPLE_FREQ_HZ, returning (time_s, flow_gpm) pairs."""
    total_time = waypoints[-1][0]
    n = int(math.ceil(total_time * SAMPLE_FREQ_HZ)) + 1
    samples = []
    seg = 0

    for i in range(n):
        t = min(i / SAMPLE_FREQ_HZ, total_time)

        while seg < len(waypoints) - 2 and waypoints[seg + 1][0] < t - 1e-9:
            seg += 1

        t0, f0 = waypoints[seg]
        t1, f1 = waypoints[seg + 1]

        if t1 - t0 < 1e-9:
            flow = f1
        else:
            alpha = max(0.0, min(1.0, (t - t0) / (t1 - t0)))
            flow = f0 + alpha * (f1 - f0)

        samples.append((f"{t:.2f}", f"{flow:.2f}"))

    return samples


def write_csv(samples: list[tuple[float, float]], filepath: str) -> None:
    """Write time_s and flow_gpm columns to a CSV file."""
    with open(filepath, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_s", "flow_gpm"])
        writer.writerows(samples)


def plot_profile(samples: list[tuple[float, float]], save_path: str | None = None) -> None:
    """Plot the flow profile and optionally save it as a PNG."""
    import matplotlib.pyplot as plt

    times = [float(s[0]) for s in samples]
    flows = [float(s[1]) for s in samples]

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(times, flows, linewidth=1.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Flow Rate (GPM)")
    ax.set_title("Flow Profile")
    ax.set_xlim(times[0], times[-1])
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150)
        print(f"Plot saved -> {save_path}")

    plt.show()


def main() -> None:
    waypoints = build_waypoints()
    samples = sample_profile(waypoints)
    write_csv(samples, OUTPUT_FILE)
    total_time = waypoints[-1][0]
    print(f"Written {len(samples)} samples over {total_time:.1f}s -> {OUTPUT_FILE}")

    if SHOW_PLOT or SAVE_PLOT:
        save_path = OUTPUT_FILE.rsplit(".", 1)[0] + ".png" if SAVE_PLOT else None
        plot_profile(samples, save_path)


if __name__ == "__main__":
    main()
