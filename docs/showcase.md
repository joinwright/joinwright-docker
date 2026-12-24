# Showcase

What joinwright-docker can do right now. The output below is real: `scripts/update_showcase.py` runs each
command and fills it in, and the check fails if it's out of date.

To add an example, write a `run` comment with the command, then run
`uv run python scripts/update_showcase.py`. Only show what works today.

## Set an environment variable

[`examples/env`](../examples/env) is a project with a Dockerfile, and
[a small generator](../examples/env/.joinwright/generators/app_port.py) that uses the experimental
`SetEnv`. These commands run it on a copy.

<!-- run: rm -rf build/showcase && mkdir -p build && cp -R examples/env build/showcase -->
```console
$ rm -rf build/showcase && mkdir -p build && cp -R examples/env build/showcase
```

A dry run shows the change:

<!-- run: cd build/showcase && joinwright run app-port --port 8080 --dry-run -->
```console
$ cd build/showcase && joinwright run app-port --port 8080 --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -1,5 +1,6 @@
 # The web app.
 FROM python:3.13-slim
+ENV APP_PORT=8080
 
 WORKDIR /app
 COPY . .

Dry run: would modify 1 file (Dockerfile). Nothing was written.
```

Only that line is new:

<!-- run: cd build/showcase && joinwright run app-port --port 8080 && cat Dockerfile -->
```console
$ cd build/showcase && joinwright run app-port --port 8080 && cat Dockerfile
modified Dockerfile

Modified 1 file. Updated .joinwright/manifest.toml.
# The web app.
FROM python:3.13-slim
ENV APP_PORT=8080

WORKDIR /app
COPY . .
CMD ["python", "-m", "app"]
```

A second run changes nothing:

<!-- run: cd build/showcase && joinwright run app-port --port 8080 -->
```console
$ cd build/showcase && joinwright run app-port --port 8080
Nothing to change; the project is already up to date.
```
<!-- run: cd build/showcase && joinwright status -->
```console
$ cd build/showcase && joinwright status
PATH         GENERATOR   WHAT                STATE
Dockerfile   app-port    ENV APP_PORT=8080   ok

The one recorded file or edit is as joinwright left it.
```

A line that was changed by hand isn't overwritten, also when the generator wants a new value:

<!-- run: cd build/showcase && perl -pi -e 's/8080/8081/' Dockerfile && joinwright status -->
```console
$ cd build/showcase && perl -pi -e 's/8080/8081/' Dockerfile && joinwright status
PATH         GENERATOR   WHAT                STATE
Dockerfile   app-port    ENV APP_PORT=8080   changed by hand

1 edit changed by hand.
```
<!-- run: cd build/showcase && joinwright run app-port --port 9000 -->
```console
$ cd build/showcase && joinwright run app-port --port 9000
Error: SetEnv 'Dockerfile': line 3 already sets APP_PORT to 8081, not 9000, and joinwright won't change it
Change line 3 of Dockerfile by hand and run again.
[exit 3]
```
