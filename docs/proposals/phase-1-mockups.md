# Phase 1: mockups

What the [brief](phase-1-brief.md)'s recommendations would look like. **None of this works yet.** The names are
from its section 7, and the output follows what joinwright 0.2.0 prints today.

All examples start from this Dockerfile. The last stage has no name:

```dockerfile
# syntax=docker/dockerfile:1
FROM node:24 AS build
WORKDIR /src
COPY . .
RUN npm ci && npm run build

FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
CMD ["./serve"]
```

## Setting values (Phase 2)

```python
from joinwright import Context, Plan, generator
from joinwright_docker.ops import LAST, set_arg, set_env, set_label


@generator("web", options=Options, identity=())
def generate(opts: Options, ctx: Context) -> Plan:
    """Set the app's version, port and title."""
    file = "Dockerfile"
    return Plan(
        [
            set_arg(file, "APP_VERSION", "dev", stage="build"),
            set_env(file, "VITE_VERSION", "$APP_VERSION", stage="build"),
            set_env(file, "APP_PORT", str(opts.port), stage=LAST),
            set_label(file, "org.opencontainers.image.title", opts.title, stage=LAST),
        ]
    )
```

```console
$ joinwright run web --port 8080 --title "My app" --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -1,10 +1,13 @@
 # syntax=docker/dockerfile:1
 FROM node:24 AS build
+ARG APP_VERSION=dev
+ENV VITE_VERSION=$APP_VERSION
 WORKDIR /src
 COPY . .
 RUN npm ci && npm run build
 
 FROM debian:trixie-slim
+ENV APP_PORT=8080
 RUN apt-get update \
     && apt-get install -y --no-install-recommends \
         ca-certificates \
@@ -12,3 +15,4 @@
     && rm -rf /var/lib/apt/lists/*
 WORKDIR /app
 CMD ["./serve"]
+LABEL org.opencontainers.image.title="My app"

Dry run: would modify 1 file (Dockerfile). Nothing was written.
```

`ENV VITE_VERSION` is below the `ARG` it uses, as in the plan. The label is at the end, where it doesn't undo the build cache.

**Another port** changes one line. This doesn't need joinwright's fix:

```console
$ joinwright run web --port 9000 --title "My app" --dry-run
--- a/Dockerfile
+++ b/Dockerfile
@@ -7,7 +7,7 @@
 RUN npm ci && npm run build
 
 FROM debian:trixie-slim
-ENV APP_PORT=8080
+ENV APP_PORT=9000
 RUN apt-get update \
     && apt-get install -y --no-install-recommends \
         ca-certificates \

Dry run: would modify 1 file (Dockerfile). Nothing was written.
```

**The manifest** has a plain `SetKey`:

```toml
[[edits]]
path = "Dockerfile"
op = "SetKey"
key = ["@last", "ENV", "APP_PORT"]
code = "\"9000\""
run = { generator = "web", options = { port = 9000, title = "My app" } }
```

**A hand edit** stops the run:

```console
$ joinwright run web --port 9001 --title "My app"
Error: 1 edit was changed by hand since joinwright made it, and the new output differs:
  Dockerfile: "@last".ENV.APP_PORT
Nothing was written.
Run with --dry-run --overwrite to see what would replace it; then --overwrite to replace it, or --keep to leave it as it is.
[exit 3]
```

## When it isn't clear where an edit goes

joinwright adds its own lines around some of these, such as *Nothing was written*.

**No `stage`, but there are two:**

```console
Error: SetKey 'Dockerfile': the file has 2 stages, so the edit has to say which: build (line 2), unnamed (line 7, the last one)
In the generator, give stage="build" or stage=LAST.
```

**A stage that isn't there.** On a later run, the same line is in joinwright's list of edits changed by hand:

```console
Error: SetKey 'Dockerfile': there's no stage 'builder'. The stages are: build (line 2), unnamed (line 7, the last one)
```

**A value set after it's used:**

```console
Error: SetKey 'Dockerfile': line 9 sets APP_PORT, but line 8 already uses it
Move line 9 above line 8 and run again.
```

**A value that extends itself:**

```console
Error: SetKey 'Dockerfile': PATH refers to itself, and no ARG PATH is above it, so it adds to a value instead of setting one
In the generator, use AddInstruction("Dockerfile", "ENV PATH=/app/bin:$PATH", before=...), where before is the first instruction that needs it.
```

**A value that refers to a variable the stage doesn't have:**

```console
Error: SetKey 'Dockerfile': APP_VERSION refers to VERSION, which is only set before the first FROM (line 1), so it would be empty
Add ARG VERSION to the stage, and run again.
```

## Adding instructions (Phase 2)

```python
AddInstruction("Dockerfile", "ENV PATH=/app/bin:$PATH", stage=LAST, before="WORKDIR")
AddInstruction("Dockerfile", "ARG APP_VERSION", stage="build", before="WORKDIR")
AddInstruction("Dockerfile", "EXPOSE 8080", stage=LAST)
```

**When the generator changes one**, it depends on joinwright's fix. Here `EXPOSE 8080` becomes `EXPOSE 9000`:

| | In the file | What the run says |
|---|---|---|
| joinwright 0.2.0 | Both lines | `EXPOSE 8080` is no longer generated, but it's still in the file |
| With the fix | `EXPOSE 9000`, in the same place | Nothing special |

## Packages, copies and stages (Phase 3)

```python
AddPackage("Dockerfile", "tini", manager="apt", stage=LAST)
CopyFromStage("Dockerfile", source="build", src="/src/dist", dest="/app/dist", stage=LAST)
AddStage(
    "Dockerfile",
    "tools",
    base="golang:1.27",
    instructions=("RUN go install example.com/tool@v1",),
)
```

```diff
--- a/Dockerfile
+++ b/Dockerfile
@@ -4,11 +4,16 @@
 COPY . .
 RUN npm ci && npm run build
 
+FROM golang:1.27 AS tools
+RUN go install example.com/tool@v1
+
 FROM debian:trixie-slim
 RUN apt-get update \
     && apt-get install -y --no-install-recommends \
         ca-certificates \
         curl \
+        tini \
     && rm -rf /var/lib/apt/lists/*
 WORKDIR /app
+COPY --from=build /src/dist /app/dist
 CMD ["./serve"]
```

- The package goes in the list that's there, one per line like the others.
- The new stage goes above the last one, so Docker still builds the same stage by default.
- `CopyFromStage` goes at the end of the stage, but above `CMD` and `ENTRYPOINT`, where people look for it.

**Nowhere safe to add a package:**

```console
Error: AddPackage 'Dockerfile': stage 'build' has no 'apt-get install' to add tini to
Add a RUN with apt-get install to that stage, and run again.
```
