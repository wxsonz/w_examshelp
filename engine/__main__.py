"""Run ExamsHelp: `python3 -m engine [command [argument]]`.

The wiring is in engine/main.py; this only turns Ctrl-C into exit code 130.
"""

import sys

from engine.main import main

if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
