from caller import call
import getpass, sys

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
