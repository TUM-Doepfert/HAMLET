"""
Phase-0 profiler for HAMLET.

Closes the one cost I could not measure remotely: the agent HEMS (Gurobi/linopy)
stage and how the §14a iteration multiplies it. Run this in your solver environment.

Usage:
    python profile_phase0.py <path_to_built_scenario> [n_timesteps]

Examples:
    # 48 hourly steps (2 days) of a §14a / dynamic-fee design (restrictions active):
    python profile_phase0.py scenarios/6_centralized_levels_dynamic_true 48
    # restriction-free baseline for comparison:
    python profile_phase0.py scenarios/2_centralized_uniform_uniform_true 48

Notes
-----
* Runs with num_workers=1 on purpose: the agent solves then happen IN-PROCESS, so
  cProfile actually sees the linopy/Gurobi time. With a worker pool, solver time hides
  in worker processes and the profile is misleading. Absolute time is therefore higher
  than a parallel run, but the *breakdown* is what we want.
* Compare a restriction design (6/8) vs a restriction-free one (1/2): the difference
  is the §14a overhead. Watch the ratio of `enwg_14a` + `deepcopy` + `run_time_series`
  to the linopy `solve` time, and how many times the timestep loop re-runs.
* Writes phase0.prof — open with `snakeviz phase0.prof` for a flame view.
"""
import sys
import cProfile
import pstats


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 48

    from hamlet.executor.setup import Executor
    import hamlet.constants as c

    # num_workers=1 -> agent optimisation runs in-process so the profiler can see it
    ex = Executor(path=path, num_workers=1, overwrite_sim=True)
    ex.setup()

    # Truncate the timetable to the first n distinct timestamps to keep the run short
    tcol = c.TC_TIMESTAMP
    keep = ex.timetable.select(tcol).unique(maintain_order=True).head(n)[tcol].to_list()
    ex.timetable = ex.timetable.filter(ex.timetable[tcol].is_in(keep))
    print(f"Profiling {len(keep)} timesteps of: {path}")

    prof = cProfile.Profile()
    prof.enable()
    try:
        ex.execute()
    finally:
        prof.disable()
        try:
            ex.cleanup()
        except Exception as e:
            print("cleanup skipped:", e)

    prof.dump_stats("phase0.prof")
    stats = pstats.Stats(prof).sort_stats("cumulative")
    print("\n================ TOP 30 BY CUMULATIVE TIME ================")
    stats.print_stats(30)
    print("\n================ FOCUS: known hot paths ================")
    stats.print_stats(
        r"enwg_14a|deepcopy|run_time_series|run_timeseries|create_nxgraph|"
        r"shortest_path|linopy|\.solve|rundcpp|runpp"
    )


if __name__ == "__main__":
    main()
