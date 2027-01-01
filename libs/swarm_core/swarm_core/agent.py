"""One decentralized auction participant."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import replace

from .bidding import bid_cost, choose_winner, make_bid
from .membership import MembershipTracker
from .merge import merge_claims
from .models import Bid, Claim, DroneState, Heartbeat, Order, Point, SwarmMessage
from .predictor import DistanceFormulaPredictor, RouteEnergyPredictor
from .zones import HomeZones


class Agent:
    """A drone agent that uses only its own state and delivered inbox messages."""

    def __init__(
        self,
        drone_id: int,
        *,
        fleet_ids: Iterable[int] = (1, 2, 3, 4, 5),
        heartbeat_timeout: float = 5.0,
        home_zones: Mapping[int, Point] | None = None,
        waiting_limit: float = 20.0,
        enable_failure_recovery: bool = True,
        depot: Point = (0.0, 0.0),
        safety_reserve_percent: float = 20.0,
        wind_speed_mps: float = 0.0,
        wind_direction_rad: float = 0.0,
        energy_predictor: RouteEnergyPredictor | None = None,
    ) -> None:
        if drone_id < 1:
            raise ValueError("drone_id must be positive")
        self.drone_id = drone_id
        self._orders: dict[str, Order] = {}
        self._bids: dict[str, dict[int, Bid]] = defaultdict(dict)
        self._claims: dict[str, Claim] = {}
        self._pending_bids: dict[str, dict[int, Bid]] = defaultdict(dict)
        self._pending_claims: dict[str, list[Claim]] = defaultdict(list)
        self._initial_claims: set[str] = set()
        self._claim_senders: dict[str, dict[int, tuple[int, int, int, float, int, int]]] = defaultdict(dict)
        self._last_claim_broadcast: dict[str, float] = {}
        self._reassigned_order_ids: set[str] = set()
        self.membership = MembershipTracker(fleet_ids, heartbeat_timeout)
        self._states: dict[int, DroneState] = {}
        self._failure_detections: dict[int, float] = {}
        self._handled_failed: set[int] = set()
        self._pending_failed_claims: dict[str, Claim] = {}
        self._reassignment_times: dict[str, float] = {}
        self._last_heartbeat = float("-inf")
        self._merge_pending = False
        self._observed_claims: dict[str, dict[tuple[int, int], Claim]] = defaultdict(dict)
        self._split_started: float | None = None
        self.zones = HomeZones(home_zones, waiting_limit) if home_zones else None
        self.enable_failure_recovery = enable_failure_recovery
        if not 0.0 <= safety_reserve_percent <= 100.0:
            raise ValueError("safety reserve must be between 0 and 100 percent")
        if wind_speed_mps < 0.0:
            raise ValueError("wind speed must be nonnegative")
        self.depot = depot
        self.safety_reserve_percent = safety_reserve_percent
        self.wind_speed_mps = wind_speed_mps
        self.wind_direction_rad = wind_direction_rad
        self.energy_predictor = energy_predictor or DistanceFormulaPredictor()

    @property
    def accepted_claims(self) -> dict[str, Claim]:
        """Return the claims currently accepted by this agent."""
        return dict(self._claims)

    @property
    def failure_detections(self) -> dict[int, float]:
        return dict(self._failure_detections)

    @property
    def reassigned_order_ids(self) -> frozenset[str]:
        return frozenset(self._reassigned_order_ids)

    @property
    def reassignment_times(self) -> dict[str, float]:
        return dict(self._reassignment_times)

    def mark_picked_up(self, order_id: str) -> Claim | None:
        claim = self._claims.get(order_id)
        if claim is None or claim.owner != self.drone_id or claim.picked_up or claim.lost:
            return None
        picked = replace(claim, version=claim.version + 1, picked_up=True, sender_id=self.drone_id)
        self._claims[order_id] = picked
        return picked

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
            elif isinstance(message, Heartbeat):
                was_failed = message.drone_id in self.membership.failed
                self.membership.heartbeat(message.drone_id, message.timestamp)
                self._handled_failed.discard(message.drone_id)
                if was_failed:
                    self._split_started = None
                    self._merge_pending = True
                previous = self._states.get(message.drone_id)
                if previous is None or message.timestamp >= self.membership.last_seen.get(message.drone_id, 0.0):
                    self._states[message.drone_id] = DroneState(message.drone_id, message.position)

        self.membership.heartbeat(self.drone_id, time)
        if self._last_heartbeat + 0.5 <= time:
            outgoing.append(Heartbeat(self.drone_id, time, state.position))
            self._last_heartbeat = time

        newly_failed = self.membership.update(time)
        for failed_id in newly_failed:
            self._failure_detections.setdefault(failed_id, time)
        failures_to_handle = set(newly_failed) - self._handled_failed
        self._handled_failed.update(failures_to_handle)
        if failures_to_handle and self.zones is not None and self._split_started is None:
            self._split_started = time

        for message in received:
            if isinstance(message, Bid):
                if message.order_id not in self._orders:
                    self._keep_best_bid(self._pending_bids[message.order_id], message)
                elif message.order_id not in self._claims:
                    self._keep_best_bid(self._bids[message.order_id], message)
            elif isinstance(message, Claim):
                self._observed_claims[message.order_id][(message.owner, message.version)] = message
                if message.sender_id is not None:
                    self._claim_senders[message.order_id][message.sender_id] = self._claim_rank(message)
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

        if self._merge_pending:
            for order_id, current in tuple(self._claims.items()):
                candidates = {current, *self._observed_claims[order_id].values()}
                costs = {}
                for candidate in candidates:
                    cost = candidate.cost
                    if cost is None and candidate.owner in self._states and order_id in self._orders:
                        cost = bid_cost(self._orders[order_id], self._states[candidate.owner])
                    costs[(order_id, candidate.owner)] = float("inf") if cost is None else cost
                merged = merge_claims(candidates, costs)
                if merged:
                    self._accept_claim(replace(merged[0], sender_id=self.drone_id), outgoing)
            self._merge_pending = False

        for claim in self._claims.values():
            if claim.owner in failures_to_handle:
                self._pending_failed_claims[claim.order_id] = claim
        reachable_ids = set(self.membership.drone_ids) - self.membership.failed
        eligible_claims = tuple(
            claim
            for claim in self._pending_failed_claims.values()
            if not claim.picked_up
            and (
                self.zones is None
                or self.zones.accepts(
                    self._orders[claim.order_id],
                    time,
                    self._failure_detections.get(claim.owner, time),
                    reachable_ids,
                )
            )
        )
        replacements = self.membership.rebid(
            eligible_claims, self._orders, {**self._states, self.drone_id: state}
        )
        replacements_by_order = {claim.order_id: claim for claim in replacements}
        for failed_claim in tuple(self._pending_failed_claims.values()):
            if not self.enable_failure_recovery:
                continue
            if failed_claim.picked_up:
                lost_claim = replace(
                    failed_claim,
                    version=failed_claim.version + 1,
                    lost=True,
                    sender_id=self.drone_id,
                )
                self._accept_claim(lost_claim, outgoing)
            else:
                replacement = replacements_by_order.get(failed_claim.order_id)
                if replacement is not None:
                    self._reassigned_order_ids.add(failed_claim.order_id)
                    self._reassignment_times.setdefault(failed_claim.order_id, time)
                    self._accept_claim(replace(replacement, sender_id=self.drone_id), outgoing)
                    self._pending_failed_claims.pop(failed_claim.order_id, None)

        # Announce a local bid once when an order becomes known.
        for order_id in sorted(self._orders):
            order = self._orders[order_id]
            if self.zones is not None and self._split_started is not None:
                if not self.zones.accepts(
                    order,
                    time,
                    max(self._split_started, order.created_at),
                    set(self.membership.drone_ids) - self.membership.failed,
                ):
                    continue
            if state.drone_id not in self._bids[order_id] and order_id not in self._initial_claims:
                required_energy = self.energy_predictor.predict_route(
                    state.position,
                    order,
                    self.depot,
                    self.wind_speed_mps,
                    self.wind_direction_rad,
                )
                if state.battery - required_energy < self.safety_reserve_percent:
                    continue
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
                self._accept_claim(
                    Claim(
                        order_id=order_id,
                        owner=winner.drone_id,
                        cost=winner.cost,
                        sender_id=self.drone_id,
                    ),
                    outgoing,
                )

        # Retry claims over lossy links until claims from every live member
        # have been observed. Once the connected group has exchanged claims,
        # no further claim traffic is generated.
        live_ids = set(self.membership.drone_ids) - self.membership.failed
        for order_id, claim in self._claims.items():
            accepted_rank = self._claim_rank(claim)
            if any(
                sender_id not in self._claim_senders[order_id]
                or self._claim_senders[order_id][sender_id] < accepted_rank
                for sender_id in live_ids
            ):
                last_sent = self._last_claim_broadcast.get(order_id, float("-inf"))
                if time - last_sent >= 1.0:
                    outgoing.append(replace(claim, sender_id=self.drone_id))
                    self._claim_senders[order_id][self.drone_id] = accepted_rank
                    self._last_claim_broadcast[order_id] = time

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

    def _claim_rank(self, claim: Claim) -> tuple[int, int, int, float, int, int]:
        """Lost/picked states are sticky; live unpicked claims use cost then ID."""
        cost = float("inf") if claim.cost is None else claim.cost
        valid_owner = int(
            claim.picked_up
            or claim.lost
            or not self.enable_failure_recovery
            or claim.owner not in self.membership.failed
        )
        return int(claim.lost), int(claim.picked_up), valid_owner, -cost, -claim.owner, claim.version

    @staticmethod
    def _keep_best_bid(bids: dict[int, Bid], bid: Bid) -> None:
        previous = bids.get(bid.drone_id)
        if previous is None or (bid.cost, bid.timestamp) < (previous.cost, previous.timestamp):
            bids[bid.drone_id] = bid

    def _accept_claim(self, claim: Claim, outgoing: list[SwarmMessage]) -> None:
        previous = self._claims.get(claim.order_id)
        if previous is None or self._claim_rank(claim) > self._claim_rank(previous):
            self._claims[claim.order_id] = claim
            self._claim_senders[claim.order_id][self.drone_id] = self._claim_rank(claim)
            # Relay a newly accepted claim so a connected multi-hop group
            # converges even when some agents missed its first broadcast.
            outgoing.append(replace(claim, sender_id=self.drone_id))
            self._last_claim_broadcast[claim.order_id] = 0.0
