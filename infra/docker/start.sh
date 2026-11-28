#!/bin/sh
# GigSim stand-in on an internal port (remove when pointing GIGSIM_BASE_URL at the official simulator)
uvicorn sim.gigsim_standin.app:app --host 127.0.0.1 --port 8081 &
exec uvicorn apps.api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
