def handle(method, path, body, accounts):
    if method == "GET" and path.startswith("/accounts/"):
        account_id = path.removeprefix("/accounts/")
        if account_id in accounts:
            return 200, dict(accounts[account_id])
    return 404, {"error": "not_found"}
