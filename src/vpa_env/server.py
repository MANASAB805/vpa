from __future__ import annotations

import uvicorn

from openenv.core.env_server import create_app

from .environment import VpaEnvironment
from .models import VpaAction, VpaObservation


app = create_app(
    env=VpaEnvironment,
    action_cls=VpaAction,
    observation_cls=VpaObservation,
    env_name="vpa",
    max_concurrent_envs=8,
)


@app.get("/")
def read_root():
    return {"status": "ok", "message": "VPA OpenEnv is running."}


def main() -> None:
    uvicorn.run("vpa_env.server:app", host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
