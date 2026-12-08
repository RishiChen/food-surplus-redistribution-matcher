"""Sub-question 4: Track allocations, handle cancellations, report food saved/unallocated, and run CLI."""

from datetime import datetime, timedelta
from typing import Any, Dict, Optional

try:
    from Backend.food_batches import list_batches, parse_time, register_batch, restore_stock
    from Backend.matcher import match_requests
    from Backend.ngo_requests import mark_cancelled, register_request, revert_allocation
except ImportError:
    from food_batches import list_batches, parse_time, register_batch, restore_stock
    from matcher import match_requests
    from ngo_requests import mark_cancelled, register_request, revert_allocation


def cancel_allocation(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    allocation_id: str,
) -> Optional[Dict[str, Any]]:
    """Cancel an active allocation and restore its quantity back to the food batch."""
    alloc = allocations.get(allocation_id.strip().upper())
    if not alloc or alloc["status"] == "Cancelled":
        return None

    alloc["status"] = "Cancelled"
    restore_stock(batches, alloc["batch_id"], alloc["quantity"])
    revert_allocation(requests, alloc["request_id"], alloc["quantity"], cancel_request=False)
    return alloc


def cancel_request(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    request_id: str,
) -> bool:
    """Cancel an NGO request and restore any allocated food back to its batches."""
    req_key = request_id.strip().upper()
    req = requests.get(req_key)
    if not req or req["status"] == "Cancelled":
        return False

    for alloc in allocations.values():
        if alloc["request_id"] == req_key and alloc["status"] == "Active":
            alloc["status"] = "Cancelled"
            restore_stock(batches, alloc["batch_id"], alloc["quantity"])
            revert_allocation(requests, req_key, alloc["quantity"], cancel_request=True)

    mark_cancelled(requests, req_key)
    return True


def generate_report(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    current_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute food saved, unallocated stock (available vs expired), cancelled qty, and demand."""
    batch_rows = list_batches(batches, current_time=current_time)

    total_registered = sum(b["initial_quantity"] for b in batch_rows)
    food_saved = sum(
        a["quantity"] for a in allocations.values() if a["status"] == "Active"
    )
    cancelled_quantity = sum(
        a["quantity"] for a in allocations.values() if a["status"] == "Cancelled"
    )
    unallocated_available = sum(
        b["remaining_quantity"] for b in batch_rows if not b["is_expired"]
    )
    unallocated_expired = sum(
        b["remaining_quantity"] for b in batch_rows if b["is_expired"]
    )
    unfulfilled_demand = sum(
        r["remaining_needed"] for r in requests.values() if r["status"] != "Cancelled"
    )

    return {
        "total_food_registered": round(total_registered, 4),
        "food_saved": round(food_saved, 4),
        "total_unallocated": round(unallocated_available + unallocated_expired, 4),
        "unallocated_available": round(unallocated_available, 4),
        "unallocated_expired": round(unallocated_expired, 4),
        "cancelled_quantity": round(cancelled_quantity, 4),
        "unfulfilled_demand": round(unfulfilled_demand, 4),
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
    """Print batches, requests, allocations, and summary report to the terminal."""
    now = current_time or datetime.now()
    print("\n" + "=" * 72)
    print(f"STATUS & REPORT (Current Time: {now.strftime('%Y-%m-%d %H:%M')})")
    print("=" * 72)

    batch_rows = list_batches(batches, current_time=now)
    print("\n--- Food Batches ---")
    if not batch_rows:
        print("  (none)")
    else:
        for b in batch_rows:
            print(
                f"  {b['batch_id']} | {b['food_type']} | Init: {_fmt_num(b['initial_quantity'])} | "
                f"Rem: {_fmt_num(b['remaining_quantity'])} | Prep: {b['prep_time']} | "
                f"Use-By: {b['use_by_time']} | [{b['status']}]"
            )

    print("\n--- NGO Requests ---")
    if not requests:
        print("  (none)")
    else:
        for r in requests.values():
            print(
                f"  {r['request_id']} | {r['ngo_name']} | Pref: {r['preference']} | "
                f"Loc: {r['location']} | Req: {_fmt_num(r['requested_quantity'])} | "
                f"Alloc: {_fmt_num(r['allocated_quantity'])} | Need: {_fmt_num(r['remaining_needed'])} | [{r['status']}]"
            )

    print("\n--- Allocations ---")
    if not allocations:
        print("  (none)")
    else:
        for a in allocations.values():
            print(
                f"  {a['allocation_id']} | Batch {a['batch_id']} -> {a['request_id']} ({a['ngo_name']}) | "
                f"{a['food_type']} | Qty: {_fmt_num(a['quantity'])} | [{a['status']}]"
            )

    report = generate_report(batches, requests, allocations, current_time=now)
    print("\n--- Summary Report ---")
    print(f"  Total Food Registered : {_fmt_num(report['total_food_registered'])}")
    print(f"  Food Saved (Allocated): {_fmt_num(report['food_saved'])}")
    print(
        f"  Total Unallocated     : {_fmt_num(report['total_unallocated'])} "
        f"(Available: {_fmt_num(report['unallocated_available'])}, "
        f"Expired: {_fmt_num(report['unallocated_expired'])})"
    )
    print(f"  Cancelled Quantity    : {_fmt_num(report['cancelled_quantity'])}")
    print(f"  Unfulfilled Demand    : {_fmt_num(report['unfulfilled_demand'])}")
    print("=" * 72)


def load_demo_data(
    batches: Dict[str, Dict[str, Any]],
    requests: Dict[str, Dict[str, Any]],
    allocations: Dict[str, Dict[str, Any]],
    now: datetime,
) -> None:
    """Populate sample data demonstrating competing NGOs, insufficient stock, and expired batch."""
    batches.clear()
    requests.clear()
    allocations.clear()

    register_batch(
        batches,
        30,
        "Veg Meals",
        (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
        (now + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"),
    )
    register_batch(
        batches,
        15,
        "Bakery",
        (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
        (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
    )
    register_request(requests, 20, "Veg Meals", "North Zone", "Hope Kitchen")
    register_request(requests, 20, "Veg Meals", "South Zone", "Care Shelter")
    register_request(requests, 10, "Bakery", "East Zone", "Sunrise Trust")


def run_cli() -> None:
    """Run the interactive Python CLI for Food Surplus Redistribution Matcher."""
    batches: Dict[str, Dict[str, Any]] = {}
    requests: Dict[str, Dict[str, Any]] = {}
    allocations: Dict[str, Dict[str, Any]] = {}
    simulated_time: Optional[datetime] = None

    print("Food Surplus Redistribution Matcher (Python CLI)")

    while True:
        effective_now = simulated_time or datetime.now()
        print(f"\n[Clock: {effective_now.strftime('%Y-%m-%d %H:%M')}]")
        print("1. Register Food Batch")
        print("2. Register NGO Request")
        print("3. Match Requests to Batches")
        print("4. Cancel Allocation")
        print("5. Cancel NGO Request")
        print("6. View Status & Report")
        print("7. Set / Reset Simulated Time")
        print("8. Load Edge-Case Demo Data")
        print("9. Reset All Data")
        print("0. Exit")

        choice = input("Select an option: ").strip()

        if choice == "1":
            try:
                food_type = input("Food type (e.g. Veg Meals): ")
                qty = float(input("Quantity: "))
                prep_time = input("Preparation time (YYYY-MM-DD HH:MM or HH:MM): ")
                use_by_time = input("Use-by time (YYYY-MM-DD HH:MM or HH:MM): ")
                batch = register_batch(batches, qty, food_type, prep_time, use_by_time)
                print(f"Registered batch {batch['batch_id']} ({batch['food_type']}, {_fmt_num(batch['initial_quantity'])} units).")
            except ValueError as exc:
                print(f"Error: {exc}")

        elif choice == "2":
            try:
                ngo_name = input("NGO name: ")
                qty = float(input("Quantity needed: "))
                pref = input("Food preference (or 'Any'): ")
                loc = input("Location: ")
                req = register_request(requests, qty, pref, loc, ngo_name)
                print(f"Registered request {req['request_id']} for {req['ngo_name']} ({_fmt_num(req['requested_quantity'])} units).")
            except ValueError as exc:
                print(f"Error: {exc}")

        elif choice == "3":
            new_allocs = match_requests(batches, requests, allocations, current_time=effective_now)
            if new_allocs:
                print(f"Created {len(new_allocs)} allocation(s):")
                for a in new_allocs:
                    print(f"  {a['allocation_id']}: {_fmt_num(a['quantity'])} of {a['food_type']} ({a['batch_id']}) -> {a['ngo_name']} ({a['request_id']})")
            else:
                print("No new eligible matches found.")

        elif choice == "4":
            alloc_id = input("Enter Allocation ID to cancel (e.g. A1): ")
            cancelled = cancel_allocation(batches, requests, allocations, alloc_id)
            if cancelled:
                print(f"Cancelled {cancelled['allocation_id']} and restored {_fmt_num(cancelled['quantity'])} units to {cancelled['batch_id']}.")
            else:
                print("Allocation not found or already cancelled.")

        elif choice == "5":
            req_id = input("Enter Request ID to cancel (e.g. R1): ")
            if cancel_request(batches, requests, allocations, req_id):
                print(f"Cancelled request {req_id.strip().upper()} and restored any allocated stock.")
            else:
                print("Request not found or already cancelled.")

        elif choice == "6":
            print_status(batches, requests, allocations, current_time=effective_now)

        elif choice == "7":
            val = input("Enter simulated time (YYYY-MM-DD HH:MM or HH:MM), or leave blank for live time: ").strip()
            if not val:
                simulated_time = None
                print("Clock reset to live system time.")
            else:
                try:
                    simulated_time = parse_time(val)
                    print(f"Simulated clock set to {simulated_time.strftime('%Y-%m-%d %H:%M')}.")
                except ValueError as exc:
                    print(f"Error: {exc}")

        elif choice == "8":
            simulated_time = None
            load_demo_data(batches, requests, allocations, datetime.now())
            print("Demo data loaded (2 competing NGOs, insufficient stock, 1 expired batch).")

        elif choice == "9":
            batches.clear()
            requests.clear()
            allocations.clear()
            simulated_time = None
            print("All data cleared.")

        elif choice == "0":
            print("Exiting.")
            break

        else:
            print("Invalid choice. Please enter 0-9.")


if __name__ == "__main__":
    run_cli()
