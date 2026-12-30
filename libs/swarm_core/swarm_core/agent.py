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
        self._pending_bids: dict[str, dict[int, Bid]] = defaultdict(dict)
        self._pending_claims: dict[str, list[Claim]] = defaultdict(list)
        self._initial_claims: set[str] = set()

    @property
    def accepted_claims(self) -> dict[str, Claim]:
        """Return the claims currently accepted by this agent."""
        return dict(self._claims)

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
                if message.order_id not in self._orders:
                    self._keep_best_bid(self._pending_bids[message.order_id], message)
                elif message.order_id not in self._claims:
                    self._keep_best_bid(self._bids[message.order_id], message)
            elif isinstance(message, Claim):
                order = self._orders.get(message.order_id)
                if order is None or time < order.created_at + order.bidding_window:
                    self._pending_claims[message.order_id].append(message)
                else:
                    self._accept_claim(message, outgoing)

        # Drain messages that arrived before their order became known. Claims
        # stay buffered until that order's bidding window has also closed.
        for order_id in tuple(self._pending_bids):
            if order_id in self._orders:
                for bid in self._pending_bids.pop(order_id).values():
                    if order_id not in self._claims:
                        self._keep_best_bid(self._bids[order_id], bid)
        for order_id in tuple(self._pending_claims):
            order = self._orders.get(order_id)
            if order is not None and time >= order.created_at + order.bidding_window:
                for claim in self._pending_claims.pop(order_id):
                    self._accept_claim(claim, outgoing)

        # Announce a local bid once when an order becomes known.
        for order_id in sorted(self._orders):
            order = self._orders[order_id]
            if state.drone_id not in self._bids[order_id] and order_id not in self._initial_claims:
                own_bid = make_bid(order, state, time)
                self._bids[order_id][state.drone_id] = own_bid
                outgoing.append(own_bid)

        goal: Point | None = None
        for order_id in sorted(self._orders):
            order = self._orders[order_id]
            bids = self._bids[order_id]
            claim = self._claims.get(order_id)
            window_closed = time >= order.created_at + order.bidding_window
            # Freeze this agent's initial local decision. Later disagreement
            # is resolved only by the total ordering in _claim_rank below.
            if window_closed and bids and order_id not in self._initial_claims:
                self._initial_claims.add(order_id)
                winner = choose_winner(bids.values())
                self._accept_claim(Claim(order_id=order_id, owner=winner.drone_id), outgoing)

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

    @staticmethod
    def _claim_rank(claim: Claim) -> tuple[int, int, int]:
        """Higher version wins, then lower owner ID, then picked-up state."""
        return claim.version, -claim.owner, int(claim.picked_up)

    @staticmethod
    def _keep_best_bid(bids: dict[int, Bid], bid: Bid) -> None:
        previous = bids.get(bid.drone_id)
        if previous is None or (bid.cost, bid.timestamp) < (previous.cost, previous.timestamp):
            bids[bid.drone_id] = bid

    def _accept_claim(self, claim: Claim, outgoing: list[SwarmMessage]) -> None:
        previous = self._claims.get(claim.order_id)
        if previous is None or self._claim_rank(claim) > self._claim_rank(previous):
            self._claims[claim.order_id] = claim
            # Relay a newly accepted claim so a connected multi-hop group
            # converges even when some agents missed its first broadcast.
            outgoing.append(claim)
