import sys

if len(sys.argv) > 1:
    from .cli import main
    raise SystemExit(main(sys.argv[1:]))

from .gui import main

raise SystemExit(main())
