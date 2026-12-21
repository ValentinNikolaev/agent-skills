def checkout(seats, orders, seat_id, customer_id):
    if seat_id not in seats or seats[seat_id] != "available":
        raise ValueError("seat unavailable")
    seats[seat_id] = "reserved"
    orders.save({"seat": seat_id, "customer": customer_id})
    return {"seat": seat_id, "customer": customer_id}
