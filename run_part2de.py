"""Compatibility entry point for part2.run_part2de."""
from part2.run_part2de import (
    HERE,
    PARAMETER_NAMES,
    note,
    key,
    store_json,
    read_json,
    benchmark_rows,
    strengthened_lp_duals,
    run_d,
    run_e,
    check_values,
    write_outputs,
    run,
    main,
)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Use the same command to resume saved cases.")
