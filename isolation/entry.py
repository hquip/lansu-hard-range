"""Port publisher. Each connection has one fixed destination, a local Unix socket."""

import asyncio
import os
from contextlib import suppress

LIMIT = 40
active = 0
DESTINATION = "/run/desk/service.sock" if os.environ.get("DESK_ONLY") == "1" else "/run/range/input.sock"


async def pipe(source, target):
    while True:
        data = await asyncio.wait_for(source.read(16384), timeout=15)
        if not data:
            if target.can_write_eof():
                target.write_eof()
            return
        target.write(data)
        await asyncio.wait_for(target.drain(), timeout=10)


async def handle(client, outbound):
    global active
    if active >= LIMIT:
        outbound.close()
        return
    active += 1
    upstream = None
    try:
        source, upstream = await asyncio.wait_for(
            asyncio.open_unix_connection(DESTINATION), timeout=2
        )
        async with asyncio.timeout(60):
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(pipe(client, upstream))
                tasks.create_task(pipe(source, outbound))
    except* (OSError, TimeoutError):
        pass
    finally:
        active -= 1
        for stream in (upstream, outbound):
            if stream:
                stream.close()
                with suppress(OSError, TimeoutError):
                    await asyncio.wait_for(stream.wait_closed(), timeout=1)


async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 7799, backlog=LIMIT)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
