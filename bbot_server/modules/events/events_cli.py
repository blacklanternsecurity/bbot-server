import typer
from pathlib import Path
from typing import Annotated

from bbot.models.pydantic import Event
from bbot_server.cli import common
from bbot_server.cli.base import BaseBBCTL, subcommand


class EventCTL(BaseBBCTL):
    command = "event"
    help = "Query, export, tail, and ingest BBOT events"
    short_help = "Query, export, tail, and ingest BBOT events"
    attach_to = "bbctl"

    @subcommand(help="List BBOT events")
    def list(
        self,
        type: Annotated[str, typer.Option("--type", "-t", help="Filter events by type")] = None,
        host: common.host = None,
        domain: common.domain = None,
        scan: Annotated[str, typer.Option("--scan", "-s", help="Filter events by scan ID")] = None,
        active: Annotated[bool, typer.Option("--active", "-a", help="Include active (non-archived) events")] = True,
        archived: Annotated[bool, typer.Option("--archived", "-r", help="Include archived events")] = False,
        json: common.json = False,
        csv: common.csv = False,
    ):
        event_list = self.bbot_server.list_events(
            type=type, host=host, domain=domain, scan=scan, active=active, archived=archived
        )

        if json:
            for event in event_list:
                self.print_pydantic_json(event)
            return

        if csv:
            for line in self.json_to_csv(event_list, fieldnames=["name", "targets"]):
                self.sys.stdout.buffer.write(line)
            return

        table = self.Table()

        table.add_column("Module")
        table.add_column("Type", style=self.COLOR)
        table.add_column("Data", style="bold")
        table.add_column("Scope")
        table.add_column("Tags")
        table.add_column("Timestamp", style=self.DARK_COLOR)
        for event in event_list:
            event_data = event.data if event.data else self.json_dumps(event.data_json).decode()
            event_data = event_data[:100] + "..." if len(event_data) > 100 else event_data
            table.add_row(
                event.module,
                event.type,
                event_data,
                event.scope_description,
                ", ".join(sorted(event.tags)),
                self.timestamp_to_human(event.timestamp),
            )
        self.stdout.print(table)

    @subcommand(
        help="Ingest BBOT scan events from a file or stdin. Events must be valid JSON.",
        epilog="Example: cat output.json | bbctl events ingest",
    )
    def ingest(
        self,
        file: Annotated[
            Path, typer.Option("--file", "-f", help="file to ingest (don't specify or use '-' to read from stdin)")
        ] = None,
    ):
        def event_generator():
            if file in (None, Path("-")):
                stream = self.sys.stdin
            else:
                stream = open(file, "r")
            for line in stream:
                try:
                    json_event = self.json.loads(line)
                    event = Event(**json_event)
                    # reject what the server cannot serialize (e.g. a lone surrogate escape) so the line is skipped
                    event.model_dump_json()
                    yield event
                except Exception as e:
                    self.log.warning(f"Invalid event JSON: {line}: {e}")

        for count, event in enumerate(event_generator()):
            self.bbot_server.insert_event(event)
            if count and count % 10 == 0:
                self.log.info(f"Ingested {count:,} events")

    @subcommand(help="Tail BBOT events")
    def tail(
        self,
        n: int = 10,
        json: common.json = False,
    ):
        for e in self.bbot_server.tail_events(n=n):
            if json:
                self.print_pydantic_json(e)
                continue

            timestamp = self.timestamp_to_human(e.timestamp)
            timestamp = f"[[{self.DARK_COLOR}]{timestamp}[/{self.DARK_COLOR}]]"
            event_type = f"[{self.COLOR}]{e.type}[/{self.COLOR}]"
            event_data = e.data if e.data else self.json_dumps(e.data_json).decode()
            event_data = event_data[:100] + "..." if len(event_data) > 100 else event_data
            event_data = f"[bold]{event_data}[/bold]"
            event_tags = ", ".join(sorted(e.tags))
            event_tags = f"[{self.DARK_COLOR}]{event_tags}[/{self.DARK_COLOR}]"
            self.stdout.print(f"{timestamp} {event_type}: {event_data} ({event_tags})")
