"""Sets the app's port and title. Run it with: joinwright run web --port 8080 --title "My app\""""

from dataclasses import dataclass, field

from joinwright import Context, Plan, generator

from joinwright_docker.ops import LAST, set_arg, set_env, set_label


@dataclass
class Options:
    port: int = field(metadata={"help": "The port the app listens on, e.g. 8080."})
    title: str | None = field(default=None, metadata={"help": "The image's title."})


@generator("web", options=Options, identity=())
def generate(opts: Options, ctx: Context) -> Plan:
    """Set the app's port and title in the Dockerfile."""
    file = "Dockerfile"
    plan = [
        set_arg(file, "APP_VERSION", "dev", stage="build"),
        set_env(file, "APP_PORT", str(opts.port), stage=LAST),
    ]
    if opts.title is not None:
        plan.append(set_label(file, "org.opencontainers.image.title", opts.title, stage=LAST))
    return Plan(plan)
