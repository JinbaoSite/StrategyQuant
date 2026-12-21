#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p .live
lock=.live/spxw.lock
running() { ! flock -n "$lock" true; }
case "${1:-status}" in
  start|local)
    if running; then echo "SPXW 已运行 PID $(cat "$lock")"; exit; fi
    args=()
    if [[ $1 == start ]]; then args+=(--publish); fi
    nohup python3 -u spxw_live.py "${args[@]}" </dev/null >>.live/spxw-console.log 2>&1 &
    pid=$!
    for n in {1..80}; do
      if running && [[ $(cat "$lock") == "$pid" ]]; then echo "SPXW PID $pid"; exit 0; fi
      sleep 0.1
    done
    exit 1;;
  status)
    if ! running; then echo 'SPXW 未运行'; exit 1; fi
    echo "SPXW 运行中 PID $(cat "$lock")"; tail -n 4 .live/spxw.log;;
  stop)
    if running; then
      pid=$(cat "$lock")
      [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] && grep -zFxq spxw_live.py "/proc/$pid/cmdline" || exit 1
      kill -TERM "$pid"; flock -w 30 "$lock" true
    fi;;
  *) echo 'spxw.sh [start|local|status|stop]' >&2; exit 2;;
esac
