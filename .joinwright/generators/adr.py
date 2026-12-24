"""The adr generator. Run it with: uvx joinwright run adr --title "..." --phase 1"""

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from joinwright import Context, Plan, generator, ops


@dataclass
class Options:
    title: str = field(metadata={"help": "The title of the decision, e.g. 'Cache parsed files'"})
    phase: int = field(metadata={"help": "The phase it's decided in, e.g. 2."})

    def __post_init__(self) -> None:
        if not self.file_name:
            raise ValueError("--title must have at least one letter or digit from a-z or 0-9")

    @property
    def file_name(self) -> str:
        title = re.sub("['\u2019]", "", self.title.lower())  # "don't" becomes "dont"
        return re.sub(r"[^a-z0-9]+", "-", title).strip("-")


def adr_number(ctx: Context, name: str) -> str:
    last = 0
    for path in ctx.glob("docs/decisions/[0-9][0-9][0-9][0-9]-*.md"):
        number, _, existing = PurePosixPath(path).stem.partition("-")
        if existing == name:
            return number  # an earlier run made it
        last = int(number)  # glob returns them sorted
    return f"{last + 1:04}"


@generator("adr", options=Options)
def generate(opts: Options, ctx: Context) -> Plan:
    """Add a decision record with the next number."""
    date = dt.date.today().isoformat()
    number = adr_number(ctx, opts.file_name)
    path = f"docs/decisions/{number}-{opts.file_name}.md"
    record = ops.Render("adr.md.j2", path, id=number, title=opts.title, date=date, phase=opts.phase)
    return Plan([ops.CreateOnce(record)])
