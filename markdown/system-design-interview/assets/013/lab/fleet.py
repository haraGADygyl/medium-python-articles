"""A fake fleet of customer webhook endpoints, one aiohttp server.

POST /hook/{customer}   a webhook delivery; behaviour depends on the customer
POST /reset             clear receipts; JSON body
                        {"run": "token", "slow": [0], "flaky": [1]}
GET  /stats             receipts, duplicates and out-of-order arrivals

Healthy customers answer 200 after 20-80 ms. A slow customer answers after
6-14 s (the sender gives up at 10 s, so about half of its deliveries time
out). A flaky customer answers 500 to 30% of deliveries.
"""
import asyncio
import random

from aiohttp import web

PORT = 58613


class Fleet:
    """Receipts per customer, judged from the receiving side."""

    def __init__(self) -> None:
        self.reset({})

    def reset(self, config: dict) -> None:
        """Forget every receipt and apply a new slow/flaky configuration."""
        self.run = config.get("run")
        self.slow = set(config.get("slow", [0]))
        self.flaky = set(config.get("flaky", [1]))
        self.highest: dict[tuple[int, int], int] = {}
        self.seen: set[tuple[int, int, int]] = set()
        self.received: dict[int, int] = {}
        self.out_of_order: dict[int, int] = {}
        self.duplicates: dict[int, int] = {}
        self.rng = random.Random(7)

    def record(self, customer: int, order_id: int, seq: int) -> None:
        """Count a receipt; flag it if a later event of the order came first."""
        key = (customer, order_id)
        self.received[customer] = self.received.get(customer, 0) + 1

        if (customer, order_id, seq) in self.seen:
            self.duplicates[customer] = self.duplicates.get(customer, 0) + 1
            return

        self.seen.add((customer, order_id, seq))

        if seq < self.highest.get(key, 0):
            self.out_of_order[customer] = (
                self.out_of_order.get(customer, 0) + 1)
        else:
            self.highest[key] = seq


fleet = Fleet()


async def hook(request: web.Request) -> web.Response:
    """One customer's webhook endpoint."""
    customer = int(request.match_info["customer"])
    body = await request.json()

    if customer in fleet.slow:
        await asyncio.sleep(fleet.rng.uniform(6.0, 14.0))
    else:
        await asyncio.sleep(fleet.rng.uniform(0.020, 0.080))

    if customer in fleet.flaky and fleet.rng.random() < 0.30:
        return web.Response(status=500)

    if body.get("run") == fleet.run:  # ignore stragglers from older runs
        fleet.record(customer, body["order_id"], body["seq"])

    return web.Response(status=200)


async def reset(request: web.Request) -> web.Response:
    """Start a fresh run."""
    fleet.reset(await request.json())

    return web.json_response({"ok": True})


async def stats(request: web.Request) -> web.Response:
    """Everything the receivers saw, keyed by customer."""
    return web.json_response({
        "received": fleet.received,
        "out_of_order": fleet.out_of_order,
        "duplicates": fleet.duplicates,
    })


def main() -> None:
    """Serve every customer endpoint on one port."""
    app = web.Application()
    app.add_routes([web.post("/hook/{customer}", hook),
                    web.post("/reset", reset),
                    web.get("/stats", stats)])
    web.run_app(app, host="127.0.0.1", port=PORT, access_log=None,
                backlog=4096)


if __name__ == "__main__":
    main()
