#!/usr/bin/env bash
# Run layout/rail_resistance.py in a throwaway environment with its pinned readers.
exec uv run --no-project --quiet --python 3.12 --with klayout==0.30.12 --with numpy==2.2.6 \
    --with scipy==1.15.3 python -I "$(dirname "${BASH_SOURCE[0]}")/rail_resistance.py" "$@"
