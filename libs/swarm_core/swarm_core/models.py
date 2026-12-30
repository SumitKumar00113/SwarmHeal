"""Plain data models shared by the ROS-independent swarm logic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

Point: TypeAlias = tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    pickup: Point
    drop: Point
    priority: int = 1
    created_at: float = 0.0
    bidding_window: float = 5.0

    def __post_init__(self) -> None:
        if not self.order_id:
            raise ValueError("order_id must not be empty")
        if len(self.pickup) == 0 or len(self.pickup) != len(self.drop):
            raise ValueError("pickup and drop must have the same nonzero dimension")
        if self.priority < 1:
            raise ValueError("priority must be at least 1")
        if self.bidding_window <= 0.0:
            raise ValueError("bidding_window must be positive")


@dataclass(frozen=True, slots=True)
class Bid:
    order_id: str
    drone_id: int
    cost: float
    timestamp: float

    def __post_init__(self) -> None:
        if not self.order_id:
            raise ValueError("order_id must not be empty")
        if self.drone_id < 1:
            raise ValueError("drone_id must be positive")
        if self.cost < 0:
            raise ValueError("cost must not be negative")


@dataclass(frozen=True, slots=True)
class Claim:
    order_id: str
    owner: int
    version: int = 1
    picked_up: bool = False
    cost: float | None = None
    sender_id: int | None = None
    lost: bool = False

    def __post_init__(self) -> None:
        if not self.order_id:
            raise ValueError("order_id must not be empty")
        if self.owner < 1:
            raise ValueError("owner must be positive")
        if self.version < 1:
            raise ValueError("version must be positive")
        if self.cost is not None and self.cost < 0:
            raise ValueError("cost must not be negative")
        if self.sender_id is not None and self.sender_id < 1:
            raise ValueError("sender_id must be positive")


@dataclass(frozen=True, slots=True)
class Heartbeat:
    drone_id: int
    timestamp: float
    position: Point

    def __post_init__(self) -> None:
        if self.drone_id < 1:
            raise ValueError("drone_id must be positive")
        if self.timestamp < 0.0:
            raise ValueError("timestamp must be nonnegative")
        if not self.position:
            raise ValueError("position must have at least one coordinate")


@dataclass(frozen=True, slots=True)
class NetworkState:
    """A network-emulator notice delivered to agents when a split changes."""

    split: bool
    timestamp: float
    groups: tuple[tuple[int, ...], ...] = ()

    def __post_init__(self) -> None:
        if self.timestamp < 0.0:
            raise ValueError("timestamp must be nonnegative")


@dataclass(frozen=True, slots=True)
class DroneState:
    drone_id: int
    position: Point
    battery: float = 100.0
    current_job: str | None = None

    def __post_init__(self) -> None:
        if self.drone_id < 1:
            raise ValueError("drone_id must be positive")
        if not self.position:
            raise ValueError("position must have at least one coordinate")
        if not 0.0 <= self.battery <= 100.0:
            raise ValueError("battery must be between 0 and 100")


SwarmMessage: TypeAlias = Order | Bid | Claim | Heartbeat | NetworkState
