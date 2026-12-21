def transfer(accounts, source, destination, amount, key):
    if amount <= 0:
        raise ValueError("amount must be positive")
    if accounts[source] < amount:
        raise ValueError("insufficient funds")
    accounts[source] -= amount
    accounts[destination] += amount
    return {"source": source, "destination": destination, "amount": amount}
