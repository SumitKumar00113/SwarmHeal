"""One decentralized auction participant."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from .bidding import choose_winner, make_bid
from .models import Bid, Claim, DroneState, Order, Point, SwarmMessage


class Agent:
    """A drone agent that uses only its own state and delivered inbox messages."""

    def __init__(self, drone_id: int) -> None:
        if drone_id < 1:
            raise ValueError("drone_id must be positive")
        self.drone_id = drone_id
        self._orders: dict[str, Order] = {}
        self._bids: dict[str, dict[int, Bid]] = defaultdict(dict)
        self._claims: dict[str, Claim] = {}

    def step(
        self,
        time: float,
        inbox: Iterable[SwarmMessage],
        state: DroneState,
    ) -> tuple[list[SwarmMessage], Point | None]:
        """Consume received messages and return outgoing messages and a goal."""
        if state.drone_id != self.drone_id:
            raise ValueError("state drone_id does not match this agent")

        outgoing: list[SwarmMessage] = []
        received = tuple(inbox)
        for message in received:
            if isinstance(message, Order):
                self._orders[message.order_id] = message

        for message in received:
            if isinstance(message, Bid):
                if message.order_id in self._orders and message.order_id not in self._claims:
                    previous = self._bids[message.order_id].get(message.drone_id)
                    if previous is None or (message.cost, message.timestamp) < (
                        previous.cost,
                        previous.timestamp,
                    ):
                        self._bids[message.order_id][message.drone_id] = message
            elif isinstance(message, Claim):
                order = self._orders.get(message.order_id)
                if order is None or time < order.created_at + order.bidding_window:
                    continue
                previous = self._claims.get(message.order_id)
                if previous is None or (message.version, -message.owner) > (
                    previous.version,
                    -previous.owner,
                ):
                    self._claims[message.order_id] = message

        # Announce a local bid once when an order becomes known.
        for order_id in sorted(self._orders):
            order = self._orders[order_id]
            if state.drone_id not in self._bids[order_id] and order_id not in self._claims:
                own_bid = make_bid(order, state, time)
                self._bids[order_id][state.drone_id] = own_bid
                outgoing.append(own_bid)

        goal: Point | None = None
        for order_id in sorted(self._orders):
            order = self._orders[order_id]
            bids = self._bids[order_id]
            claim = self._claims.get(order_id)
            window_closed = time >= order.created_at + order.bidding_window
            if window_closed and bids:
                winner = choose_winner(bids.values())
                if claim is None or claim.owner != winner.drone_id:
                    claim = Claim(order_id=order_id, owner=winner.drone_id)
                    self._claims[order_id] = claim
                    outgoing.append(claim)

        for order_id in sorted(self._orders, reverse=True):
            claim = self._claims.get(order_id)
            if claim is None or claim.owner != state.drone_id:
                continue
            if state.current_job is not None and state.current_job != order_id:
                continue
            order = self._orders[order_id]
            goal = order.drop if claim.picked_up else order.pickup
            break

        return outgoing, goal
