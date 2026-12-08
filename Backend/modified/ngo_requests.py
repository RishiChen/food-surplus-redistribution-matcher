"""Sub-question 2: Register and manage NGO food requests (with transport distance)."""

from typing import Any, Dict, List


def register_request(
    requests: Dict[str, Dict[str, Any]],
    quantity_kg: float,
    preference: str,
    location: str,
    ngo_name: str = "",
    distance_km: float = 0.0,
) -> Dict[str, Any]:
    """Register an NGO request with quantity (kg), preference, location, and transport distance (km)."""
    if quantity_kg <= 0:
        raise ValueError("Requested quantity (kg) must be greater than zero.")
    if distance_km < 0:
        raise ValueError("Distance (km) cannot be negative.")
    clean_pref = preference.strip() or "Any"
    clean_loc = location.strip()
    if not clean_loc:
        raise ValueError("Location is required.")

    idx = len(requests) + 1
    request_id = f"R{idx}"
    clean_ngo = ngo_name.strip() or f"NGO-{idx}"

    req = {
        "request_id": request_id,
        "ngo_name": clean_ngo,
        "requested_quantity": float(quantity_kg),
        "allocated_quantity": 0.0,
        "remaining_needed": float(quantity_kg),
        "preference": clean_pref,
        "location": clean_loc,
        "distance_km": float(distance_km),
        "status": "Pending",
    }
    requests[request_id] = req
    return req


def get_open_requests(
    requests: Dict[str, Dict[str, Any]],
    exclude_request_id: str = "",
) -> List[Dict[str, Any]]:
    """Return waiting queue requests that still need food and are not cancelled."""
    return [
        req
        for req in requests.values()
        if req["status"] != "Cancelled"
        and req["remaining_needed"] > 0
        and req["request_id"] != exclude_request_id
    ]


def record_allocation(
    requests: Dict[str, Dict[str, Any]], request_id: str, amount_kg: float
) -> None:
    """Update a request's allocated and remaining quantities (kg) after a match."""
    req = requests.get(request_id)
    if not req or amount_kg <= 0:
        return
    req["allocated_quantity"] = round(req["allocated_quantity"] + amount_kg, 4)
    req["remaining_needed"] = round(
        max(0.0, req["requested_quantity"] - req["allocated_quantity"]), 4
    )
    req["status"] = "Allocated" if req["remaining_needed"] == 0 else "Partial"


def revert_allocation(
    requests: Dict[str, Dict[str, Any]],
    request_id: str,
    amount_kg: float,
    cancel_request: bool = False,
) -> None:
    """Revert allocated quantity on a request due to cancellation."""
    req = requests.get(request_id)
    if not req:
        return
    req["allocated_quantity"] = round(max(0.0, req["allocated_quantity"] - amount_kg), 4)
    if cancel_request:
        req["remaining_needed"] = 0.0
        req["status"] = "Cancelled"
    else:
        req["remaining_needed"] = round(
            max(0.0, req["requested_quantity"] - req["allocated_quantity"]), 4
        )
        if req["allocated_quantity"] > 0:
            req["status"] = "Partial" if req["remaining_needed"] > 0 else "Allocated"
        else:
            req["status"] = "Pending"


def mark_cancelled(requests: Dict[str, Dict[str, Any]], request_id: str) -> bool:
    """Mark an NGO request as cancelled."""
    req = requests.get(request_id)
    if not req or req["status"] == "Cancelled":
        return False
    req["remaining_needed"] = 0.0
    req["status"] = "Cancelled"
    return True
