def delete_request(store, request_id, observed_status):
    if observed_status != "waiting":
        return False
    del store[request_id]
    return True


def status_label(status):
    return status.title()


def displayed_total(amounts):
    return sum(amounts)
