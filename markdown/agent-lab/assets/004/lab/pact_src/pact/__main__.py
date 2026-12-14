"""python -m pact check PACKAGE"""

import sys

from pact.checker import check

if len(sys.argv) != 3 or sys.argv[1] != "check":
    sys.exit(__doc__)

problems = check(sys.argv[2])
print("\n".join(problems) or "all declared rules hold")
sys.exit(1 if problems else 0)
