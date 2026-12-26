# frozen-exe entry: import the package main and hand over argv
import sys

from cosmo.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
