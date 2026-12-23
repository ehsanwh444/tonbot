import importlib.util
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import qfix  # رفع ارور اطلاعات عضویت کوارک

spec = importlib.util.spec_from_file_location("main", os.path.join(BASE, "core.py"))
core = importlib.util.module_from_spec(spec)
sys.modules["main"] = core
spec.loader.exec_module(core)

import walletfix  # همه‌ی فایل‌های اضافه را به ترتیب لود می‌کند

core.main()
