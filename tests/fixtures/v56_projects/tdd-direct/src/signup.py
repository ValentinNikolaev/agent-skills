def validate_signup(data):
    if not isinstance(data.get("username"), str) or not data["username"].strip():
        return "username_invalid"
    if not isinstance(data.get("email"), str) or "@" not in data["email"]:
        return "email_invalid"
    return None
