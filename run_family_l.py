"""Compatibility entry point for part2.run_family_l."""
from part2.run_family_l import DIRECTORY, case_key, read_csv, save_csv, run, main


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Run the same command again to resume completed cases.")
