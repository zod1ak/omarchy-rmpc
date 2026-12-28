#!/usr/bin/env bash
# Apply only the visualizer settings. Preserve the player's settings and bar layout.
set -euo pipefail

widget=io.github.qempexe.omaudix
omarchy-shell "$widget" status >/dev/null
omarchy-shell "$widget" set vizStyle led
omarchy-shell "$widget" set barCount 16
omarchy-shell "$widget" set vizWidth 72
omarchy-shell "$widget" set sensitivity 75
omarchy-shell "$widget" set smoothing 55
omarchy-shell "$widget" set fps 60
omarchy-shell "$widget" set engine auto
