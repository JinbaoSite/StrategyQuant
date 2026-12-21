#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p .live
lock=.live/spxw.lock
unit=strategyquant-spxw.service
managed() {
  [[ -d /run/systemd/system ]] && systemctl is-enabled --quiet "$unit" 2>/dev/null
}
running() { ! flock -n "$lock" true; }
case "${1:-status}" in
  enable-service)
    if managed; then
      systemctl start "$unit"
    else
      if running; then echo "已存在独立 SPXW 进程，不能同时接管" >&2; exit 1; fi
      python3 spxw_service.py
      systemctl enable --now "$PWD/.live/$unit"
    fi
    systemctl is-active "$unit"
    ;;
  start|local)
    if [[ $1 == start ]] && managed; then systemctl start "$unit"; exit; fi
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
    if running && ! flock -n live.lock true && [[ $(cat "$lock") == "$(cat live.lock)" ]]; then
      echo "SPXW 与 Gate 共用主进程，不能单独终止。" >&2; exit 1
    fi
    if managed; then systemctl stop "$unit"; exit; fi
    if running; then
      pid=$(cat "$lock")
      [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] && grep -zFxq spxw_live.py "/proc/$pid/cmdline" || exit 1
      kill -TERM "$pid"; flock -w 30 "$lock" true
    fi;;
  *) echo 'spxw.sh [enable-service|start|local|status|stop]' >&2; exit 2;;
esac
