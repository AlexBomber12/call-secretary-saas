from caller import call
import getpass, sys

if sys.argv[1] == "mail":
    import requests
    address = input("Synthetic address > ").strip().lower()
    if not address.endswith("@example.invalid"):
        raise ValueError("synthetic addresses only")
    messages = requests.get("http://peer:8000/test-mail", timeout=3).json()
    print(next((m["code"] for m in reversed(messages) if m["email"] == address), "No test mail"))
    sys.exit(0)

line = int(input("Synthetic line 1, 2 or 3 > "))
if line not in (1, 2, 3):
    raise ValueError("line")
if sys.argv[1] == "verify":
    code = getpass.getpass("Challenge > ")
    if len(code) != 6 or not code.isdigit():
        raise ValueError("digits")
    call(line, code=code)
else:
    call(line, n=42)
