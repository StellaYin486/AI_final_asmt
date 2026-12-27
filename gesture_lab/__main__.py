"""Offline setup by default. The camera starts only on a separate user action."""
import argparse
from .protocol import PHASES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, default="pilot")
    args = parser.parse_args()
    from .window import Lab
    lab = Lab(args.phase)
    lab.root.mainloop()


if __name__ == "__main__":
    main()
