"""Run one simulated RCP over its own HDLC Unix stream."""

import argparse
from pathlib import Path
import socket
import subprocess

RCP = "/sim/examples/apps/ncp/ot-rcp"


def relay(path: Path, radio_id: int) -> None:
    with socket.socket(socket.AF_UNIX) as server:
        server.settimeout(180)
        server.bind(str(path))
        server.listen(1)
        stream, _ = server.accept()
        with stream:
            # The pinned simulation UART supports non-TTY stdin/stdout.
            # Share the duplex descriptor directly to avoid PTY hangup races.
            subprocess.run(
                [RCP, str(radio_id)], stdin=stream, stdout=stream, check=True
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", type=int, choices=(2, 3))
    args = parser.parse_args()
    relay(Path("/lab-spinel") / f"radio-{args.id}.sock", args.id)
