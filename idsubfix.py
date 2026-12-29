import re
import secrets
import idfinder
import idsub
import main as m
from main import *

idfinder.FIND_RE = re.compile(r"^(?:/find|/id|/whois|آیدی|ایدی|پیدا)\s+(\S+)$", re.I)
idfinder.BARE_RE = re.compile(r"^@([A-Za-z0-9_]{3,32})$")
idsub.secrets = secrets

if __name__ == "__main__":
    m.main()


#END
