"""`RunningTurn`: the events of a chat turn, for the connections that follow it."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

from tests.web.conftest import WIKI_ID
from tests.web.test_chat import ask, sse_events
from web.state import RunningTurn


def _names(events):
    return [(e["event"], e["data"], e["id"]) for e in events]


def test_two_connections_receive_every_event_and_one_that_reconnects_only_the_rest():
    async def scenario():
        turn = RunningTurn(("tales", "c1"), None)

        async def collect(start=0):
            return [event async for event in turn.follow(start)]

        first = asyncio.create_task(collect())
        await asyncio.sleep(0)
        turn.publish({"event": "chunk", "data": "a"})
        await asyncio.sleep(0)
        second, third = asyncio.create_task(collect()), asyncio.create_task(collect(1))
        await asyncio.sleep(0)
        turn.publish({"event": "verification", "data": "b"})
        turn.end()
        return await asyncio.gather(first, second, third)

    # In a thread: Playwright keeps an event loop in the main one when the browser tests ran before.
    with ThreadPoolExecutor(1) as pool:
        first, second, third = pool.submit(lambda: asyncio.run(scenario())).result()
    assert _names(first) == [("chunk", "a", "0"), ("verification", "b", "1"), ("done", "", "2")]
    assert second == first and third == first[1:]


def test_the_stream_of_an_ended_turn_can_be_opened_again(client):
    """A page rendered just before the end of the turn opens the stream just after it."""
    url = f"/w/{WIKI_ID}/chat/{ask(client)}/stream"
    first = client.get(url).text
    assert sse_events(client.get(url).text) == sse_events(first)
    resumed = sse_events(client.get(url, headers={"Last-Event-ID": "0"}).text)
    assert resumed == sse_events(first)[1:]
