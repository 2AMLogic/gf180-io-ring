#!/usr/bin/env bash
# Repeat the esd_pad forward-drop check of sim/gpio-corners with the metal of layout/gf180_io_ring.gds in series.
#   sim/pad-clamp-routed/run.sh            one 15-corner request -> `klt sim` batch fleet; writes records/<UTC stamp>/
#   sim/pad-clamp-routed/run.sh --resume RECORD_DIR   finish an interrupted run; a finished record is left as it is
#   sim/pad-clamp-routed/run.sh --probe    ONE corner (ss, 125 C), local, printed only. Not evidence.
# The runner, shared with the other routed-metal bench, is sim/routed_run.sh.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DUT='`design/gpio.spice` (its two clamp diodes) with the metal of `layout/gf180_io_ring.gds`'
. "$HERE/../routed_run.sh"
