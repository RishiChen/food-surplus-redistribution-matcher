"""Sub-question 3: Match NGO requests by allocation policy and compare policies."""

import copy
from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    from Backend.food_batches import deduct_stock, get_eligible_batches
    from Backend.ngo_requests import get_open_requests, record_allocation
except ImportError:
    from food_batches import deduct_stock, get_eligible_batches
    from ngo_requests import get_open_requests, record_allocation

VALID_POLICIES = ("earliest_use_by", "largest_unmet")


def match_requests(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
    speed_kmph: float = 30.0,
    policy: str = "earliest_use_by",
    exclude_request_id: str = "",
) -> List[Dict[str, Any]]:
    """Match open NGO requests to eligible batches under a stated allocation policy.

    Policies:
    - 'earliest_use_by': Processes requests in FIFO order, picking earliest expiring eligible batches.
    - 'largest_unmet': Processes requests with the largest remaining unmet need first.

    Enforces:
    - Food-safety transport window (distance_km / speed_kmph must fit before use-by time)
    - Partial fulfillment when stock is insufficient
    - No over-allocation across competing NGOs
    """
    if policy not in VALID_POLICIES:
        raise ValueError(f"Unsupported policy '{policy}'. Choose from {VALID_POLICIES}.")
    if speed_kmph <= 0:
        raise ValueError("Transport speed must be greater than zero.")

    now = current_time or datetime.now()
    new_allocations: List[Dict[str, Any]] = []
    open_requests = get_open_requests(requests, exclude_request_id=exclude_request_id)

    if policy == "largest_unmet":
        open_requests.sort(key=lambda r: r["remaining_needed"], reverse=True)

    if policy == "earliest_use_by":
        # Allocate batch-by-batch in earliest use-by order across matching open requests
        all_eligible = get_eligible_batches(
            batches, food_type=None, current_time=now, distance_km=0.0, speed_kmph=speed_kmph
        )
        for batch in all_eligible:
            if batch["remaining_quantity"] <= 0:
                continue
            for req in open_requests:
                if req["remaining_needed"] <= 0 or batch["remaining_quantity"] <= 0:
                    continue
                pref = req["preference"].strip().lower()
                if pref and pref != "any" and batch["food_type"].lower() != pref:
                    continue
                # Check transport safety window for this specific NGO distance
                eligible_for_ngo = get_eligible_batches(
                    {batch["batch_id"]: batch},
                    food_type=req["preference"],
                    current_time=now,
                    distance_km=req.get("distance_km", 0.0),
                    speed_kmph=speed_kmph,
                )
                if not eligible_for_ngo:
                    continue

                alloc_qty = min(batch["remaining_quantity"], req["remaining_needed"])
                deducted = deduct_stock(batches, batch["batch_id"], alloc_qty)
                if deducted <= 0:
                    continue
                new_allocations.append(
                    _save_allocation(requests, allocations, batch, req, deducted, now, policy)
                )
    else:
        # largest_unmet: satisfy largest unmet request first from earliest expiring eligible batches
        for req in open_requests:
            if req["remaining_needed"] <= 0:
                continue
            eligible_batches = get_eligible_batches(
                batches,
                food_type=req["preference"],
                current_time=now,
                distance_km=req.get("distance_km", 0.0),
                speed_kmph=speed_kmph,
            )
            for batch in eligible_batches:
                if req["remaining_needed"] <= 0:
                    break
                if batch["remaining_quantity"] <= 0:
                    continue
                alloc_qty = min(batch["remaining_quantity"], req["remaining_needed"])
                deducted = deduct_stock(batches, batch["batch_id"], alloc_qty)
                if deducted <= 0:
                    continue
                new_allocations.append(
                    _save_allocation(requests, allocations, batch, req, deducted, now, policy)
                )

    return new_allocations


def _save_allocation(
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    batch: Dict[str, Any],
    req: Dict[str, Any],
    deducted: float,
    now: datetime,
    policy: str,
) -> Dict[str, Any]:
    record_allocation(requests, req["request_id"], deducted)
    allocation_id = f"A{len(allocations) + 1}"
    allocation = {
        "allocation_id": allocation_id,
        "batch_id": batch["batch_id"],
        "request_id": req["request_id"],
        "ngo_name": req["ngo_name"],
        "food_type": batch["food_type"],
        "location": req["location"],
        "distance_km": req.get("distance_km", 0.0),
        "quantity": float(deducted),
        "policy": policy,
        "status": "Active",
        "timestamp": now.strftime("%Y-%m-%d %H:%M"),
    }
    allocations[allocation_id] = allocation
    return allocation


def compare_policies(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
    speed_kmph: float = 30.0,
) -> Dict[str, Dict[str, Any]]:
    """Simulate and compare 'earliest_use_by' vs 'largest_unmet' on the exact same snapshot."""
    now = current_time or datetime.now()
    results: Dict[str, Dict[str, Any]] = {}

    for policy in VALID_POLICIES:
        sim_batches = copy.deepcopy(batches)
        sim_requests = copy.deepcopy(requests)
        sim_allocations: Dict[str, Dict[str, Any]] = {}

        created = match_requests(
            sim_batches,
            sim_requests,
            sim_allocations,
            current_time=now,
            speed_kmph=speed_kmph,
            policy=policy,
        )

        total_surplus_kg = sum(b["initial_quantity"] for b in sim_batches.values())
        food_saved_kg = sum(a["quantity"] for a in created)
        saved_pct = round((food_saved_kg / total_surplus_kg) * 100, 2) if total_surplus_kg > 0 else 0.0
        unfulfilled_kg = sum(
            r["remaining_needed"] for r in sim_requests.values() if r["status"] != "Cancelled"
        )
        fully_met = sum(1 for r in sim_requests.values() if r["status"] == "Allocated")
        partially_met = sum(1 for r in sim_requests.values() if r["status"] == "Partial")

        results[policy] = {
            "policy": policy,
            "allocations_count": len(created),
            "food_saved_kg": round(food_saved_kg, 4),
            "total_surplus_kg": round(total_surplus_kg, 4),
            "food_saved_percent": saved_pct,
            "unfulfilled_demand_kg": round(unfulfilled_kg, 4),
            "fully_met_requests": fully_met,
            "partially_met_requests": partially_met,
            "allocations": created,
        }

    return results
