#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p .live
running() { ! flock -n live.lock true; }
case "${1:-start}" in
  start|wait)
    if running; then echo "任务已在运行 PID $(cat live.lock)"; exit 0; fi
    export TZ=Asia/Shanghai
    nohup python3 -u live.py </dev/null >>.live/console.log 2>&1 &
    pid=$!
    for n in {1..100}; do
      if running && [[ $(cat live.lock) == "$pid" ]]; then
        echo "已启动 PID $pid，日志 .live/live.log"
        if [[ ${1:-start} == wait ]]; then wait "$pid"; fi
        exit 0
      fi
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.1
    done
    echo "启动未确认，请检查 .live/console.log" >&2
    exit 1 ;;
  status)
    if running; then echo "正在运行 PID $(cat live.lock)"; else echo "任务未运行"; exit 1; fi
    tail -n 6 .live/live.log ;;
  stop)
    if ! running; then echo "任务未运行"; exit 0; fi
    pid=$(cat live.lock)
    [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] && grep -zFxq live.py "/proc/$pid/cmdline" || exit 1
    kill -TERM "$pid"
    flock -w 10 live.lock true
    echo "任务已停止" ;;
  *) echo "用法 ./run.sh [start|status|stop]" >&2; exit 2 ;;
esac
