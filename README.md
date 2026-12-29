# joinwright-docker

Dockerfile editing and Docker generators for [joinwright](https://github.com/joinwright/joinwright).

**Not ready to use yet.** So far, a generator can set `ENV`, `ARG` and `LABEL` values in a stage of a Dockerfile:

```python
from joinwright import Plan
from joinwright_docker.ops import LAST, set_env

Plan([set_env("Dockerfile", "APP_PORT", "8080", stage=LAST)])
```

The [showcase](docs/showcase.md) has it at work, and the [plan](docs/plan.md) says what's coming, and in what order.

## Develop

```bash
uv sync
git config core.hooksPath .githooks
bash scripts/check.sh
```

[`docs/workflow.md`](docs/workflow.md) says how changes are made.

## License

[MIT](LICENSE)
