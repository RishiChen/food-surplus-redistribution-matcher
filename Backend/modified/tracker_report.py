"""Sub-question 4: Track allocations, re-allocate cancelled stock to waiting queue, report kg & %, and run CLI."""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

try:
    from Backend.food_batches import list_batches, parse_time, register_batch, restore_stock
    from Backend.matcher import compare_policies, match_requests
    from Backend.ngo_requests import mark_cancelled, register_request, revert_allocation
except ImportError:
    from food_batches import list_batches, parse_time, register_batch, restore_stock
    from matcher import compare_policies, match_requests
    from ngo_requests import mark_cancelled, register_request, revert_allocation


def cancel_allocation(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    allocation_id: str,
    reallocate: bool = True,
    current_time: Optional[datetime] = None,
    speed_kmph: float = 30.0,
    policy: str = "earliest_use_by",
) -> Optional[Dict[str, Any]]:
    """Cancel an active allocation, restore stock, and optionally re-allocate to the waiting queue."""
    alloc = allocations.get(allocation_id.strip().upper())
    if not alloc or alloc["status"] == "Cancelled":
        return None

    alloc["status"] = "Cancelled"
    restore_stock(batches, alloc["batch_id"], alloc["quantity"])
    revert_allocation(requests, alloc["request_id"], alloc["quantity"], cancel_request=False)

    reallocated: List[Dict[str, Any]] = []
    if reallocate:
        reallocated = match_requests(
            batches,
            requests,
            allocations,
            current_time=current_time,
            speed_kmph=speed_kmph,
            policy=policy,
            exclude_request_id=alloc["request_id"],
        )

    return {"cancelled": alloc, "reallocated": reallocated}


def cancel_request(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    request_id: str,
    reallocate: bool = True,
    current_time: Optional[datetime] = None,
    speed_kmph: float = 30.0,
    policy: str = "earliest_use_by",
) -> Optional[List[Dict[str, Any]]]:
    """Cancel an NGO request, restore allocated stock, and re-allocate to waiting requests."""
    req_key = request_id.strip().upper()
    req = requests.get(req_key)
    if not req or req["status"] == "Cancelled":
        return None

    for alloc in allocations.values():
        if alloc["request_id"] == req_key and alloc["status"] == "Active":
            alloc["status"] = "Cancelled"
            restore_stock(batches, alloc["batch_id"], alloc["quantity"])
            revert_allocation(requests, req_key, alloc["quantity"], cancel_request=True)

    mark_cancelled(requests, req_key)

    reallocated: List[Dict[str, Any]] = []
    if reallocate:
        reallocated = match_requests(
            batches,
            requests,
            allocations,
            current_time=current_time,
            speed_kmph=speed_kmph,
            policy=policy,
        )
    return reallocated


def generate_report(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Report food saved in kg and as a percentage of total surplus, plus unallocated breakdown."""
    batch_rows = list_batches(batches, current_time=current_time)

    total_surplus_kg = sum(b["initial_quantity"] for b in batch_rows)
    food_saved_kg = sum(
        a["quantity"] for a in allocations.values() if a["status"] == "Active"
    )
    food_saved_percent = (
        round((food_saved_kg / total_surplus_kg) * 100, 2) if total_surplus_kg > 0 else 0.0
    )
    cancelled_kg = sum(
        a["quantity"] for a in allocations.values() if a["status"] == "Cancelled"
    )
    unallocated_available_kg = sum(
        b["remaining_quantity"] for b in batch_rows if not b["is_expired"]
    )
    unallocated_expired_kg = sum(
        b["remaining_quantity"] for b in batch_rows if b["is_expired"]
    )
    unfulfilled_demand_kg = sum(
        r["remaining_needed"] for r in requests.values() if r["status"] != "Cancelled"
    )

    return {
        "total_surplus_kg": round(total_surplus_kg, 4),
        "food_saved_kg": round(food_saved_kg, 4),
        "food_saved_percent": food_saved_percent,
        "total_unallocated_kg": round(unallocated_available_kg + unallocated_expired_kg, 4),
        "unallocated_available_kg": round(unallocated_available_kg, 4),
        "unallocated_expired_kg": round(unallocated_expired_kg, 4),
        "cancelled_kg": round(cancelled_kg, 4),
        "unfulfilled_demand_kg": round(unfulfilled_demand_kg, 4),
        "total_batches": len(batch_rows),
        "total_requests": len(requests),
        "active_allocations": sum(
            1 for a in allocations.values() if a["status"] == "Active"
        ),
        "cancelled_allocations": sum(
            1 for a in allocations.values() if a["status"] == "Cancelled"
        ),
    }


def _fmt_num(val: float) -> str:
    return str(int(val)) if val == int(val) else f"{val:g}"


def print_status(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
) -> None:
    """Print batches, requests, allocations, and summary report (kg and %) to terminal."""
    now = current_time or datetime.now()
    print("\n" + "=" * 78)
    print(f"STATUS & REPORT (Current Time: {now.strftime('%Y-%m-%d %H:%M')})")
    print("=" * 78)

    batch_rows = list_batches(batches, current_time=now)
    print("\n--- Food Batches ---")
    if not batch_rows:
        print("  (none)")
    else:
        for b in batch_rows:
            print(
                f"  {b['batch_id']} | {b['food_type']} | Init: {_fmt_num(b['initial_quantity'])} kg | "
                f"Rem: {_fmt_num(b['remaining_quantity'])} kg | Prep: {b['prep_time']} | "
                f"Use-By: {b['use_by_time']} | [{b['status']}]"
            )

    print("\n--- NGO Requests ---")
    if not requests:
        print("  (none)")
    else:
        for r in requests.values():
            print(
                f"  {r['request_id']} | {r['ngo_name']} | Pref: {r['preference']} | "
                f"Loc: {r['location']} ({_fmt_num(r.get('distance_km', 0))} km) | "
                f"Req: {_fmt_num(r['requested_quantity'])} kg | "
                f"Alloc: {_fmt_num(r['allocated_quantity'])} kg | "
                f"Need: {_fmt_num(r['remaining_needed'])} kg | [{r['status']}]"
            )

    print("\n--- Allocations ---")
    if not allocations:
        print("  (none)")
    else:
        for a in allocations.values():
            print(
                f"  {a['allocation_id']} | Batch {a['batch_id']} -> {a['request_id']} ({a['ngo_name']}) | "
                f"{a['food_type']} | Qty: {_fmt_num(a['quantity'])} kg | "
                f"Policy: {a.get('policy', 'earliest_use_by')} | [{a['status']}]"
            )

    report = generate_report(batches, requests, allocations, current_time=now)
    print("\n--- Summary Report ---")
    print(f"  Total Surplus Registered : {_fmt_num(report['total_surplus_kg'])} kg")
    print(
        f"  Food Saved (Allocated)   : {_fmt_num(report['food_saved_kg'])} kg "
        f"({report['food_saved_percent']}% of total surplus)"
    )
    print(
        f"  Total Unallocated        : {_fmt_num(report['total_unallocated_kg'])} kg "
        f"(Available: {_fmt_num(report['unallocated_available_kg'])} kg, "
        f"Expired: {_fmt_num(report['unallocated_expired_kg'])} kg)"
    )
    print(f"  Cancelled Quantity       : {_fmt_num(report['cancelled_kg'])} kg")
    print(f"  Unfulfilled Demand       : {_fmt_num(report['unfulfilled_demand_kg'])} kg")
    print("=" * 78)


def print_policy_comparison(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
    speed_kmph: float = 30.0,
) -> None:
    """Run and display a side-by-side comparison of both allocation policies on the same data."""
    comparison = compare_policies(batches, requests, current_time=current_time, speed_kmph=speed_kmph)
    print("\n" + "=" * 78)
    print(f"POLICY COMPARISON (Speed: {_fmt_num(speed_kmph)} km/h)")
    print("=" * 78)
    for policy_name, res in comparison.items():
        print(f"\nPolicy: {policy_name}")
        print(
            f"  Food Saved      : {_fmt_num(res['food_saved_kg'])} kg "
            f"({res['food_saved_percent']}% of {_fmt_num(res['total_surplus_kg'])} kg)"
        )
        print(f"  Unfulfilled     : {_fmt_num(res['unfulfilled_demand_kg'])} kg")
        print(
            f"  Requests Met    : Full={res['fully_met_requests']}, "
            f"Partial={res['partially_met_requests']}"
        )
        print(f"  Allocations     : {res['allocations_count']}")
        for a in res["allocations"]:
            print(
                f"    - {a['batch_id']} -> {a['request_id']} ({a['ngo_name']}): "
                f"{_fmt_num(a['quantity'])} kg"
            )
    print("=" * 78)


def load_demo_data(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    now: datetime,
) -> None:
    """Populate demo data showing safety window, competing NGOs, partial fulfillment, and expiry."""
    batches.clear()
    requests.clear()
    allocations.clear()

    # B1 expires in 1 hour: 30 km @ 30 km/h takes 1.0h (eligible), 45 km takes 1.5h (fails safety window)
    register_batch(
        batches,
        25,
        "Veg Meals",
        (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
        (now + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
    )
    # B2 expires in 4 hours
    register_batch(
        batches,
        15,
        "Veg Meals",
        (now - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M"),
        (now + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M"),
    )
    # B3 already expired
    register_batch(
        batches,
        10,
        "Bakery",
        (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
        (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
    )

    register_request(requests, 15, "Veg Meals", "Near Hub", "Hope Kitchen", distance_km=15)
    register_request(requests, 30, "Veg Meals", "Far Hub", "Care Shelter", distance_km=45)
    register_request(requests, 20, "Veg Meals", "Mid Hub", "Helping Hands", distance_km=20)
    register_request(requests, 10, "Bakery", "East Zone", "Sunrise Trust", distance_km=5)


def run_cli() -> None:
    """Run the interactive Python CLI for Food Surplus Redistribution Matcher."""
    batches: Dict[str, Dict[str, Any]] = {}
    requests: Dict[str, Dict[str, Any]] = {}
    allocations: Dict[str, Dict[str, Any]] = {}
    simulated_time: Optional[datetime] = None
    speed_kmph: float = 30.0
    policy: str = "earliest_use_by"

    print("Food Surplus Redistribution Matcher (Python CLI)")

    while True:
        effective_now = simulated_time or datetime.now()
        print(
            f"\n[Clock: {effective_now.strftime('%Y-%m-%d %H:%M')} | "
            f"Speed: {_fmt_num(speed_kmph)} km/h | Policy: {policy}]"
        )
        print("1. Register Food Batch (kg)")
        print("2. Register NGO Request (kg + distance)")
        print("3. Match Requests by Current Policy")
        print("4. Compare Both Policies on Current Data")
        print("5. Cancel Allocation (Auto Re-allocate to Queue)")
        print("6. Cancel NGO Request (Auto Re-allocate to Queue)")
        print("7. View Status & Report (kg & %)")
        print("8. Set Policy / Transport Speed / Simulated Time")
        print("9. Load Demo Data")
        print("10. Reset All Data")
        print("0. Exit")

        choice = input("Select an option: ").strip()

        if choice == "1":
            try:
                food_type = input("Food type (e.g. Veg Meals): ")
                qty = float(input("Quantity (kg): "))
                prep_time = input("Preparation time (YYYY-MM-DD HH:MM or HH:MM): ")
                use_by_time = input("Use-by time (YYYY-MM-DD HH:MM or HH:MM): ")
                batch = register_batch(batches, qty, food_type, prep_time, use_by_time)
                print(
                    f"Registered batch {batch['batch_id']} ({batch['food_type']}, "
                    f"{_fmt_num(batch['initial_quantity'])} kg)."
                )
            except ValueError as exc:
                print(f"Error: {exc}")

        elif choice == "2":
            try:
                ngo_name = input("NGO name: ")
                qty = float(input("Quantity needed (kg): "))
                pref = input("Food preference (or 'Any'): ")
                loc = input("Location: ")
                dist = float(input("Transport distance from kitchen (km, e.g. 10): ") or 0)
                req = register_request(requests, qty, pref, loc, ngo_name, distance_km=dist)
                print(
                    f"Registered request {req['request_id']} for {req['ngo_name']} "
                    f"({_fmt_num(req['requested_quantity'])} kg, {_fmt_num(req['distance_km'])} km)."
                )
            except ValueError as exc:
                print(f"Error: {exc}")

        elif choice == "3":
            new_allocs = match_requests(
                batches,
                requests,
                allocations,
                current_time=effective_now,
                speed_kmph=speed_kmph,
                policy=policy,
            )
            if new_allocs:
                print(f"Created {len(new_allocs)} allocation(s) using '{policy}':")
                for a in new_allocs:
                    print(
                        f"  {a['allocation_id']}: {_fmt_num(a['quantity'])} kg of {a['food_type']} "
                        f"({a['batch_id']}) -> {a['ngo_name']} ({a['request_id']})"
                    )
            else:
                print("No new eligible matches found (check safety window, preferences, or stock).")

        elif choice == "4":
            print_policy_comparison(
                batches, requests, current_time=effective_now, speed_kmph=speed_kmph
            )

        elif choice == "5":
            alloc_id = input("Enter Allocation ID to cancel (e.g. A1): ")
            res = cancel_allocation(
                batches,
                requests,
                allocations,
                alloc_id,
                reallocate=True,
                current_time=effective_now,
                speed_kmph=speed_kmph,
                policy=policy,
            )
            if res:
                c = res["cancelled"]
                print(
                    f"Cancelled {c['allocation_id']} and restored {_fmt_num(c['quantity'])} kg to {c['batch_id']}."
                )
                if res["reallocated"]:
                    print(f"Re-allocated freed stock to waiting queue ({len(res['reallocated'])} match(es)):")
                    for a in res["reallocated"]:
                        print(f"  {a['allocation_id']}: {_fmt_num(a['quantity'])} kg -> {a['ngo_name']} ({a['request_id']})")
            else:
                print("Allocation not found or already cancelled.")

        elif choice == "6":
            req_id = input("Enter Request ID to cancel (e.g. R1): ")
            reallocs = cancel_request(
                batches,
                requests,
                allocations,
                req_id,
                reallocate=True,
                current_time=effective_now,
                speed_kmph=speed_kmph,
                policy=policy,
            )
            if reallocs is not None:
                print(f"Cancelled request {req_id.strip().upper()} and restored any allocated stock.")
                if reallocs:
                    print(f"Re-allocated freed stock to waiting queue ({len(reallocs)} match(es)):")
                    for a in reallocs:
                        print(f"  {a['allocation_id']}: {_fmt_num(a['quantity'])} kg -> {a['ngo_name']} ({a['request_id']})")
            else:
                print("Request not found or already cancelled.")

        elif choice == "7":
            print_status(batches, requests, allocations, current_time=effective_now)

        elif choice == "8":
            p_in = input("Policy ('1' = earliest_use_by, '2' = largest_unmet, blank to keep): ").strip()
            if p_in == "1":
                policy = "earliest_use_by"
            elif p_in == "2":
                policy = "largest_unmet"

            spd_in = input(f"Transport speed km/h (current {_fmt_num(speed_kmph)}, blank to keep): ").strip()
            if spd_in:
                try:
                    val = float(spd_in)
                    if val <= 0:
                        raise ValueError("Speed must be > 0.")
                    speed_kmph = val
                except ValueError as exc:
                    print(f"Speed unchanged: {exc}")

            t_in = input("Simulated time (YYYY-MM-DD HH:MM or HH:MM, 'live' to reset, blank to keep): ").strip()
            if t_in.lower() == "live":
                simulated_time = None
            elif t_in:
                try:
                    simulated_time = parse_time(t_in)
                except ValueError as exc:
                    print(f"Time unchanged: {exc}")

        elif choice == "9":
            simulated_time = None
            load_demo_data(batches, requests, allocations, datetime.now())
            print("Demo data loaded.")

        elif choice == "10":
            batches.clear()
            requests.clear()
            allocations.clear()
            simulated_time = None
            print("All data cleared.")

        elif choice == "0":
            print("Exiting.")
            break

        else:
            print("Invalid choice. Please enter 0-10.")


if __name__ == "__main__":
    run_cli()
