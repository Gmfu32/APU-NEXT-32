"""Older name for the demo seed. It now fills the whole linked demo world.

    python scripts/seed_dashboard_demo.py           # same as: python scripts/seed_demo_world.py
    python scripts/seed_dashboard_demo.py --remove  # same as: python scripts/seed_demo_world.py --remove

See scripts/seed_demo_world.py. The dashboard, the student pages and the employer
pages all read the same demo records now, so their numbers agree.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_demo_world import main_cli  # noqa: E402

if __name__ == "__main__":
    print("seed_dashboard_demo.py now runs seed_demo_world.py, which fills every portal.")
    main_cli()
