"""Sub-question 1: Register food batches and enforce food-safety transport window."""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional


def parse_time(time_str: str) -> datetime:
    """Parse a datetime string (YYYY-MM-DD HH:MM, YYYY-MM-DDTHH:MM, or HH:MM)."""
    cleaned = time_str.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%H:%M"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            if fmt == "%H:%M":
                now = datetime.now()
                return parsed.replace(year=now.year, month=now.month, day=now.day)
            return parsed
        except ValueError:
            continue
    raise ValueError(
        f"Invalid time format: '{time_str}'. Use YYYY-MM-DD HH:MM or HH:MM."
    )


def register_batch(
    batches: Dict[str, Dict[str, Any]],
    quantity_kg: float,
    food_type: str,
    prep_time: str,
    use_by_time: str,
) -> Dict[str, Any]:
    """Register a food batch with quantity (kg), food type, preparation time, and use-by time."""
    if quantity_kg <= 0:
        raise ValueError("Quantity (kg) must be greater than zero.")
    clean_type = food_type.strip()
    if not clean_type:
        raise ValueError("Food type is required.")

    prep_dt = parse_time(prep_time)
    use_by_dt = parse_time(use_by_time)
    if use_by_dt <= prep_dt:
        raise ValueError("Use-by time must be after preparation time.")

    batch_id = f"B{len(batches) + 1}"
    batch = {
        "batch_id": batch_id,
        "food_type": clean_type,
        "initial_quantity": float(quantity_kg),
        "remaining_quantity": float(quantity_kg),
        "prep_time": prep_dt.strftime("%Y-%m-%d %H:%M"),
        "use_by_time": use_by_dt.strftime("%Y-%m-%d %H:%M"),
        "prep_dt": prep_dt,
        "use_by_dt": use_by_dt,
    }
    batches[batch_id] = batch
    return batch


def is_expired(batch: Dict[str, Any], current_time: Optional[datetime] = None) -> bool:
    """Return True if the batch has reached or passed its use-by time."""
    now = current_time or datetime.now()
    return now >= batch["use_by_dt"]


def has_safety_window(
    batch: Dict[str, Any],
    distance_km: float,
    speed_kmph: float,
    current_time: Optional[datetime] = None,
) -> bool:
    """Return True if enough time remains before use-by for transport (distance / speed)."""
    if speed_kmph <= 0:
        raise ValueError("Transport speed must be greater than zero.")
    if distance_km < 0:
        raise ValueError("Distance cannot be negative.")

    now = current_time or datetime.now()
    if is_expired(batch, now):
        return False

    transport_hours = distance_km / speed_kmph
    arrival_time = now + timedelta(hours=transport_hours)
    return arrival_time <= batch["use_by_dt"]


def get_eligible_batches(
    batches: Dict[str, Dict[str, Any]],
    food_type: Optional[str] = None,
    current_time: Optional[datetime] = None,
    distance_km: float = 0.0,
    speed_kmph: float = 30.0,
) -> List[Dict[str, Any]]:
    """Return batches that have stock, match food type, and pass the food-safety transport window."""
    now = current_time or datetime.now()
    pref = food_type.strip().lower() if food_type else ""
    eligible = []

    for batch in batches.values():
        if batch["remaining_quantity"] <= 0:
            continue
        if not has_safety_window(batch, distance_km, speed_kmph, current_time=now):
            continue
        if pref and pref != "any" and batch["food_type"].lower() != pref:
            continue
        eligible.append(batch)

    eligible.sort(key=lambda b: b["use_by_dt"])
    return eligible


def deduct_stock(batches: Dict[str, Dict[str, Any]], batch_id: str, amount_kg: float) -> float:
    """Deduct up to available stock (kg) from a batch and return the deducted amount."""
    batch = batches.get(batch_id)
    if not batch or amount_kg <= 0:
        return 0.0
    deducted = min(batch["remaining_quantity"], float(amount_kg))
    batch["remaining_quantity"] = round(batch["remaining_quantity"] - deducted, 4)
    return deducted


def restore_stock(batches: Dict[str, Dict[str, Any]], batch_id: str, amount_kg: float) -> float:
    """Restore cancelled allocation quantity (kg) back to the batch without exceeding initial stock."""
    batch = batches.get(batch_id)
    if not batch or amount_kg <= 0:
        return 0.0
    restored = min(float(amount_kg), batch["initial_quantity"] - batch["remaining_quantity"])
    batch["remaining_quantity"] = round(batch["remaining_quantity"] + restored, 4)
    return restored


def list_batches(
    batches: Dict[str, Dict[str, Any]], current_time: Optional[datetime] = None
) -> List[Dict[str, Any]]:
    """Return all batches with computed status labels."""
    now = current_time or datetime.now()
    result = []
    for batch in batches.values():
        expired = is_expired(batch, now)
        if batch["remaining_quantity"] <= 0:
            status = "Depleted"
        elif expired:
            status = "Expired"
        else:
            status = "Available"

        item = {k: v for k, v in batch.items() if k not in ("prep_dt", "use_by_dt")}
        item["status"] = status
        item["is_expired"] = expired
        result.append(item)
    return result
