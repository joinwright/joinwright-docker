# joinwright-docker

Dockerfile editing and Docker generators for [joinwright](https://github.com/joinwright/joinwright).

**Not ready to use yet.** So far there's one experimental operation, which sets an `ENV` value in a
simple Dockerfile. The [showcase](docs/showcase.md) has it at work, and the [plan](docs/plan.md) says
what's coming, and in what order.

## Develop

```bash
uv sync
git config core.hooksPath .githooks
bash scripts/check.sh
```

[`docs/workflow.md`](docs/workflow.md) says how changes are made.

## License

[MIT](LICENSE)
