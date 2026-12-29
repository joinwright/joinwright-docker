# Showcase

What joinwright-docker can do right now. The output below is real: `scripts/update_showcase.py` runs each
command and fills it in, and the check fails if it's out of date.

To add an example, write a `run` comment with the command, then run
`uv run python scripts/update_showcase.py`. Only show what works today.

## Set values in a stage

[`examples/values`](../examples/values) is a project whose Dockerfile has two stages, and
[a small generator](../examples/values/.joinwright/generators/web.py) that uses `set_arg`, `set_env` and `set_label`. These
commands run it on a copy.

<!-- run: rm -rf build/showcase && mkdir -p build && cp -R examples/values build/showcase -->
```console
$ rm -rf build/showcase && mkdir -p build && cp -R examples/values build/showcase
```

A dry run shows the change. Each value goes to the stage it's for, and no other line changes:

<!-- run: cd build/showcase && joinwright run web --port 8080 --title "My app" --dry-run -->
```console
$ cd build/showcase && joinwright run web --port 8080 --title "My app" --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -1,5 +1,6 @@
 # syntax=docker/dockerfile:1
 FROM node:24 AS build
+ARG APP_VERSION=dev
 WORKDIR /src
 COPY . .
 # The bundler needs a lot of memory.
@@ -7,6 +8,8 @@
     && npm run build
 
 FROM python:3.13-slim
+ENV APP_PORT=8080
 WORKDIR /app
 COPY --from=build /src/dist static
 CMD ["python", "-m", "app"]
+LABEL org.opencontainers.image.title="My app"

Dry run: would modify 1 file (Dockerfile). Nothing was written.
```

Run for real, it changes the file once. A second run changes nothing:

<!-- run: cd build/showcase && joinwright run web --port 8080 --title "My app" -->
```console
$ cd build/showcase && joinwright run web --port 8080 --title "My app"
modified Dockerfile

Modified 1 file. Updated .joinwright/manifest.toml.
```
<!-- run: cd build/showcase && joinwright run web --port 8080 --title "My app" -->
```console
$ cd build/showcase && joinwright run web --port 8080 --title "My app"
Nothing to change; the project is already up to date.
```
<!-- run: cd build/showcase && joinwright status -->
```console
$ cd build/showcase && joinwright status
PATH         GENERATOR   WHAT                                              STATE
Dockerfile   web         "@last".ENV.APP_PORT = "8080"                     ok
Dockerfile   web         "@last".LABEL."org.opencontainers.image.title"…   ok
Dockerfile   web         build.ARG.APP_VERSION = "dev"                     ok

All 3 recorded files and edits are as joinwright left them.
```

## Change a value

Another port changes the line that's there:

<!-- run: cd build/showcase && joinwright run web --port 9000 --title "My app" --dry-run -->
```console
$ cd build/showcase && joinwright run web --port 9000 --title "My app" --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -8,7 +8,7 @@
     && npm run build
 
 FROM python:3.13-slim
-ENV APP_PORT=8080
+ENV APP_PORT=9000
 WORKDIR /app
 COPY --from=build /src/dist static
 CMD ["python", "-m", "app"]

Dry run: would modify 1 file (Dockerfile). Nothing was written.
```

A line that was changed by hand isn't overwritten without being asked:

<!-- run: cd build/showcase && perl -pi -e 's/8080/8081/' Dockerfile && joinwright run web --port 9000 --title "My app" -->
```console
$ cd build/showcase && perl -pi -e 's/8080/8081/' Dockerfile && joinwright run web --port 9000 --title "My app"
Error: 1 edit was changed by hand since joinwright made it, and the new output differs:
  Dockerfile: "@last".ENV.APP_PORT
Nothing was written.
Run with --dry-run --overwrite to see what would replace it; then --overwrite to replace it, or --keep to leave it as it is.
[exit 3]
```

`--keep` would leave the `8081`. `--overwrite` replaces it:

<!-- run: cd build/showcase && joinwright run web --port 9000 --title "My app" --overwrite && grep PORT Dockerfile -->
```console
$ cd build/showcase && joinwright run web --port 9000 --title "My app" --overwrite && grep PORT Dockerfile
modified Dockerfile

Modified 1 file. Updated .joinwright/manifest.toml.
ENV APP_PORT=9000
```

## Remove a value

Without `--title`, the generator doesn't make the label any more. The run says so, and `joinwright prune` removes it:

<!-- run: cd build/showcase && joinwright run web --port 9000 -->
```console
$ cd build/showcase && joinwright run web --port 9000
Warning: this run leaves out --title 'My app', which web --port 9000 --title 'My app' had, so that option is back to its default. To change some options and keep the others, use 'joinwright regenerate web'.
Warning: web no longer generates this, and it's still in the project:
  Dockerfile: "@last".LABEL."org.opencontainers.image.title" = "My app"
To remove it, run 'joinwright prune' (--dry-run shows what it does).
Nothing to change; the project is already up to date. Updated .joinwright/manifest.toml.
```
<!-- run: cd build/showcase && joinwright prune --dry-run -->
```console
$ cd build/showcase && joinwright prune --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -12,4 +12,3 @@
 WORKDIR /app
 COPY --from=build /src/dist static
 CMD ["python", "-m", "app"]
-LABEL org.opencontainers.image.title="My app"

Dry run: would modify 1 file. Nothing was written.
```

## When the stage isn't there

Someone renamed the stage `build`. The run stops and lists the stages there are:

<!-- run: cd build/showcase && perl -pi -e 's/AS build/AS bundle/' Dockerfile && joinwright run web --port 9000 -->
```console
$ cd build/showcase && perl -pi -e 's/AS build/AS bundle/' Dockerfile && joinwright run web --port 9000
Error: 1 edit was changed by hand since joinwright made it, and the new output differs:
  Dockerfile: build.ARG.APP_VERSION
    SetKey 'Dockerfile': there's no stage 'build'. The stages are: bundle (line 2), unnamed (line 10, the last one)
Nothing was written.
--overwrite can't replace the ones with a reason below them: change those by hand and run again, or run with --keep to leave hand edits as they are.
[exit 3]
```
