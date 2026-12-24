"""Sets the port the app listens on. Run it with: joinwright run app-port --port 8080"""

from dataclasses import dataclass, field

from joinwright import Context, Plan, generator

from joinwright_docker.experimental import SetEnv


@dataclass
class Options:
    port: int = field(metadata={"help": "The port the app listens on, e.g. 8080."})


@generator("app-port", options=Options, identity=())
def generate(opts: Options, ctx: Context) -> Plan:
    """Set APP_PORT in the Dockerfile."""
    return Plan([SetEnv("Dockerfile", "APP_PORT", str(opts.port))])
