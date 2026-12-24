"""Older name for the demo seed. It now fills the whole linked demo world.

    python scripts/seed_career_support_demo.py                     # same as: python scripts/seed_demo_world.py
    python scripts/seed_career_support_demo.py --student you@x.com # also a peer request sent to your real student account
    python scripts/seed_career_support_demo.py --remove            # same as: python scripts/seed_demo_world.py --remove

See scripts/seed_demo_world.py. Career Support slots, bookings and peer requests
now belong to the same demo students the other pages show.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_demo_world import main_cli  # noqa: E402

if __name__ == "__main__":
    print("seed_career_support_demo.py now runs seed_demo_world.py, which fills every portal.")
    main_cli()
