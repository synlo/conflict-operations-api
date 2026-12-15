"""A fictional supply run for a single depot. Run with Python 3.9 or newer."""


def record_delivery(receipts: dict[str, int], delivery_id: str, crates: int) -> bool:
    """Return True for a new delivery, False for a repeat of the same report."""
    if crates < 1:
        raise ValueError("A delivery must contain at least one crate.")
    if delivery_id in receipts:
        if receipts[delivery_id] != crates:
            raise ValueError(f"{delivery_id} was already recorded with a different count.")
        return False
    receipts[delivery_id] = crates
    return True


def main() -> None:
    opening_stock = 10
    receipts = {}
    reports = [
        ("RUN-01", 8),
        ("RUN-01", 8),
        ("RUN-02", 4),
    ]

    print(f"Morton depot opens with {opening_stock} crates.")
    for delivery_id, crates in reports:
        accepted = record_delivery(receipts, delivery_id, crates)
        message = f"received {crates} crates" if accepted else "repeat report"
        stock = opening_stock + sum(receipts.values())
        print(f"{delivery_id} | {message} | {stock} in stock")


if __name__ == "__main__":
    main()
