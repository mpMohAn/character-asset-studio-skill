#!/usr/bin/env python3
"""Compatibility entry point for the old manual-mask command only."""
import sys
from mask_cutout import main as mask_main


def main(argv=None):
    args=list(sys.argv[1:] if argv is None else argv)
    if args and args[0]=="cutout" and not any(
            arg.split("=",1)[0] in ("--receipt","--refine-foreground") for arg in args[1:]):
        return mask_main(args[1:])
    print("Local AI moved to extensions/cas-local-ai/scripts/local_ai.py in the CAS repository. "
          "For manual masks use scripts/mask_cutout.py SOURCE OUTPUT --mask MASK.",file=sys.stderr)
    return 2


if __name__=="__main__":
    raise SystemExit(main())
