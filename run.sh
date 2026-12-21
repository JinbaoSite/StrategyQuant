#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p .live
running() { ! flock -n live.lock true; }
case "${1:-start}" in
  start|wait)
    export TZ=Asia/Shanghai
    # Start either missing worker without disturbing an existing paper account.
    if running; then
      echo "Gate 已在运行 PID $(cat live.lock)"
      if [[ ${1:-start} == wait ]] && ! ./spxw.sh status >/dev/null &&
         ! systemctl is-enabled --quiet strategyquant-spxw.service 2>/dev/null; then
        exec python3 -u spxw_live.py --publish
      fi
      ./spxw.sh start
      exit 0
    fi
    nohup python3 -u live.py </dev/null >>.live/console.log 2>&1 &
    pid=$!
    for n in {1..100}; do
      if running && [[ $(cat live.lock) == "$pid" ]]; then
        echo "已启动 PID $pid，日志 .live/live.log"
        ./spxw.sh start
        if [[ ${1:-start} == wait ]]; then wait "$pid"; fi
        exit 0
      fi
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.1
    done
    echo "启动未确认，请检查 .live/console.log" >&2
    exit 1 ;;
  status)
    rc=0
    if running; then echo "Gate 正在运行 PID $(cat live.lock)"; tail -n 4 .live/live.log
    else echo "Gate 未运行"; rc=1; fi
    ./spxw.sh status || rc=1
    exit "$rc" ;;
  stop)
    ./spxw.sh stop
    if ! running; then echo "任务未运行"; exit 0; fi
    pid=$(cat live.lock)
    [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] && grep -zFxq live.py "/proc/$pid/cmdline" || exit 1
    kill -TERM "$pid"
    flock -w 10 live.lock true
    echo "任务已停止" ;;
  *) echo "用法 ./run.sh [start|status|stop]" >&2; exit 2 ;;
esac
