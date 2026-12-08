"""Sub-question 3: Match NGO requests to eligible food batches without over-allocating."""

from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    from Backend.food_batches import deduct_stock, get_eligible_batches
    from Backend.ngo_requests import get_open_requests, record_allocation
except ImportError:
    from food_batches import deduct_stock, get_eligible_batches
    from ngo_requests import get_open_requests, record_allocation


def match_requests(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Match open NGO requests to eligible non-expired batches without exceeding stock.

    Handles:
    - Expired batches (skipped)
    - Insufficient quantity (partial allocation up to remaining batch stock)
    - Two NGOs requesting the same batch (stock is deducted sequentially)
    """
    now = current_time or datetime.now()
    new_allocations: List[Dict[str, Any]] = []

    for req in get_open_requests(requests):
        if req["remaining_needed"] <= 0:
            continue

        eligible_batches = get_eligible_batches(
            batches, food_type=req["preference"], current_time=now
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

            record_allocation(requests, req["request_id"], deducted)
            allocation_id = f"A{len(allocations) + 1}"
            allocation = {
                "allocation_id": allocation_id,
                "batch_id": batch["batch_id"],
                "request_id": req["request_id"],
                "ngo_name": req["ngo_name"],
                "food_type": batch["food_type"],
                "location": req["location"],
                "quantity": float(deducted),
                "status": "Active",
                "timestamp": now.strftime("%Y-%m-%d %H:%M"),
            }
            allocations[allocation_id] = allocation
            new_allocations.append(allocation)

    return new_allocations
