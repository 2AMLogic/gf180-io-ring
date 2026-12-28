#!/usr/bin/env bash
# Repeat the rail-clamp pulses with the routed metal of layout/gf180_io_ring.gds included.
#   sim/rail-clamp-routed/run.sh            three 15-corner requests -> `klt sim` batch fleet; writes records/<UTC stamp>/
#   sim/rail-clamp-routed/run.sh --resume RECORD_DIR   finish an interrupted run; a finished record is left as it is
#   sim/rail-clamp-routed/run.sh --probe    ONE corner (ss, 125 C) per deck, local, printed only. Not evidence.
# The runner, shared with the other routed-metal bench, is sim/routed_run.sh.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DUT='`design/dvdd_pad.spice`, `design/dvss_pad.spice`, `design/core_pad.spice` with the metal of `layout/gf180_io_ring.gds`'
. "$HERE/../routed_run.sh"
