"""Order / inventory / energy layers for the warehouse simulation.

Order state machine: CREATED → ALLOCATED → PICKING → TRANSPORTING →
UNLOADING → PACKING → READY_TO_SHIP → COMPLETED / FAILED.

Inventory: SKU-level stock with reserved quantities; orders reserve stock at
creation and release it on completion/failure.

EnergyAgent: battery thresholds (below 25% prefer charging, below 15% force),
charging reservations (one AGV per charger), charge until 80%, then return
to the dispatch pool.  Waiting robots park at CHARGE_WAIT_POINT.
"""

from __future__ import annotations

import random
from typing import Any

ORDER_STATES = [
    "CREATED",
    "ALLOCATED",
    "PICKING",
    "TRANSPORTING",
    "UNLOADING",
    "PACKING",
    "READY_TO_SHIP",
    "COMPLETED",
    "FAILED",
]

TASK_KINDS = ["TransportTask", "UnloadTask", "PackTask", "ChargeTask", "RecoveryTask"]


def create_orders(
    count: int,
    seed: int,
    skus: list[str] | None = None,
    now: float = 0.0,
    release_interval: float = 2.0,
    inbound_ratio: float = 0.3,
) -> list[dict[str, Any]]:
    """Create `count` orders with staggered release times (avoid burst).

    *inbound_ratio* of orders are INBOUND (receiving → storage, robot LOAD_AGV
    hand-off at the workcell); the rest are OUTBOUND (storage → shipping,
    robot UNLOAD_AGV).  Inbound orders are the only trigger for LOAD_AGV
    robot actions and RackSlot quantity increases.
    """
    rng = random.Random(seed + 11)
    available_skus = skus or [f"SKU-{1000 + i}" for i in range(40)]
    orders: list[dict[str, Any]] = []
    for i in range(count):
        n_items = 1 + rng.randint(0, 2)
        items = [
            {
                "sku": available_skus[rng.randrange(len(available_skus))],
                "quantity": rng.randint(1, 3),
            }
            for _ in range(n_items)
        ]
        priority = 5 if rng.random() < 0.15 else rng.randint(1, 4)
        orders.append(
            {
                "id": f"SO-{i + 1:04d}",
                "priority": priority,
                "items": items,
                "type": "inbound" if rng.random() < inbound_ratio else "outbound",
                "status": "CREATED",
                "created_at": now + i * release_interval,
                "release_at": now + i * release_interval,
                "deadline": now + i * release_interval + 240.0,
                "reserved": False,
                "task_ids": [],
                "completed_at": None,
            }
        )
    return orders


def build_inventory(orders: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Create inventory with enough stock to fulfil the order book."""
    inventory: dict[str, dict[str, Any]] = {}
    for order in orders:
        for item in order["items"]:
            sku = item["sku"]
            if sku not in inventory:
                inventory[sku] = {
                    "sku": sku,
                    "quantity": 0,
                    "reserved_quantity": 0,
                    "location": "STORAGE",
                }
            inventory[sku]["quantity"] += 20  # generous base stock
    return inventory


def reserve_inventory(
    inventory: dict[str, dict[str, Any]],
    order: dict[str, Any],
) -> bool:
    """Reserve stock for an order. Returns False if insufficient."""
    if order.get("reserved"):
        return True
    for item in order["items"]:
        sku = item["sku"]
        slot = inventory.get(sku)
        if slot is None:
            return False
        available = slot["quantity"] - slot["reserved_quantity"]
        if available < item["quantity"]:
            return False
    for item in order["items"]:
        inventory[item["sku"]]["reserved_quantity"] += item["quantity"]
    order["reserved"] = True
    order["status"] = "ALLOCATED"
    return True


def release_inventory(
    inventory: dict[str, dict[str, Any]],
    order: dict[str, Any],
) -> None:
    for item in order["items"]:
        slot = inventory.get(item["sku"])
        if slot:
            slot["reserved_quantity"] = max(
                0, slot["reserved_quantity"] - item["quantity"]
            )
    order["reserved"] = False


def consume_inventory(
    inventory: dict[str, dict[str, Any]],
    order: dict[str, Any],
) -> None:
    """Deduct reserved stock when the order ships."""
    for item in order["items"]:
        slot = inventory.get(item["sku"])
        if slot:
            slot["quantity"] = max(0, slot["quantity"] - item["quantity"])
            slot["reserved_quantity"] = max(
                0, slot["reserved_quantity"] - item["quantity"]
            )
    order["reserved"] = False


# ---------------------------------------------------------------
# EnergyAgent
# ---------------------------------------------------------------


class EnergyAgent:
    def __init__(
        self,
        prefer_charge_threshold: float = 25.0,
        force_charge_threshold: float = 15.0,
        charge_target: float = 80.0,
        charge_speed: float = 6.0,  # % per second
    ) -> None:
        self.prefer_threshold = prefer_charge_threshold
        self.force_threshold = force_charge_threshold
        self.charge_target = charge_target
        self.charge_speed = charge_speed
        self.charging_queue: dict[str, list[str]] = {}  # charger_id -> agv ids
        self.events: list[str] = []

    def decide(
        self,
        robot: dict[str, Any],
        chargers: dict[str, dict[str, Any]],
        now: float,
    ) -> str | None:
        """Return a decision: 'charge' | 'idle' | None."""
        battery = robot["battery"]
        state = robot["state"]
        if state in {"charging", "to_charge", "waiting_charge"}:
            return None
        if battery <= self.force_threshold and state == "idle":
            return "charge"
        if battery <= self.prefer_threshold and state == "idle":
            return "charge"
        return None

    def pick_charger(
        self, chargers: dict[str, dict[str, Any]]
    ) -> tuple[str, bool]:
        """Pick a free charger. Returns (charger_id, occupied_new)."""
        free = [
            (cid, c) for cid, c in chargers.items() if not c.get("occupied_by")
        ]
        if free:
            return free[0][0], False
        # all busy — find one with shortest queue
        best = min(
            chargers.items(),
            key=lambda kv: len(self.charging_queue.get(kv[0], [])),
        )
        return best[0], True

    def advance(self, robot: dict[str, Any], dt: float) -> list[str]:
        """Advance charging. Returns events."""
        events: list[str] = []
        if robot["state"] == "charging":
            robot["battery"] = min(100.0, robot["battery"] + self.charge_speed * dt)
            robot["remaining"] -= dt
            if robot["battery"] >= self.charge_target or robot["remaining"] <= 0:
                robot["state"] = "idle"
                robot["remaining"] = 0.0
                events.append(
                    f"ENERGY {robot['id']} CHARGED battery={robot['battery']:.0f}%"
                )
        return events

    def serialize(self) -> dict[str, Any]:
        return {
            "queue": self.charging_queue,
            "events": self.events[-20:],
        }
