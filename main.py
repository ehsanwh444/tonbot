
# ==========================================
# GIFTORA MANAGEMENT
# MAIN + AUTO LOADER
# ==========================================

import importlib.util
import os
import sys
import logging

# PART 1 - PATHS

BASE = os.path.dirname(os.path.abspath(__file__))
EXTENSIONS_DIR = os.path.join(BASE, "extensions")

sys.path.insert(0, BASE)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger("Giftora")

#END


# ==========================================
# PART 2 - LOAD OLD CORE
# ==========================================

import qfix

spec = importlib.util.spec_from_file_location(
    "main",
    os.path.join(BASE, "core.py")
)

if spec is None or spec.loader is None:
    raise RuntimeError("core.py قابل بارگذاری نیست")

core = importlib.util.module_from_spec(spec)

sys.modules["main"] = core

spec.loader.exec_module(core)

# بارگذاری زنجیره قبلی افزونه‌ها
# این import را حذف نکن
import walletfix

log.info("Old extensions loaded successfully")

#END


# ==========================================
# PART 3 - AUTO LOAD NEW EXTENSIONS
# ==========================================

def load_extensions():

    os.makedirs(EXTENSIONS_DIR, exist_ok=True)

    files = sorted(
        file for file in os.listdir(EXTENSIONS_DIR)
        if file.endswith(".py")
        and not file.startswith("_")
    )

    loaded = []
    failed = []

    for filename in files:

        name = filename[:-3]
        path = os.path.join(EXTENSIONS_DIR, filename)

        if name in sys.modules:
            log.warning(
                "Extension name conflict: %s",
                name
            )
            failed.append(name)
            continue

        try:

            spec = importlib.util.spec_from_file_location(
                name,
                path
            )

            if spec is None or spec.loader is None:
                raise ImportError("Invalid extension file")

            module = importlib.util.module_from_spec(spec)

            sys.modules[name] = module

            spec.loader.exec_module(module)

            loaded.append(name)

            log.info(
                "Extension loaded: %s",
                name
            )

        except Exception:

            sys.modules.pop(name, None)

            failed.append(name)

            log.exception(
                "Extension failed: %s",
                name
            )

    log.info(
        "Extension report | Loaded: %s | Failed: %s",
        len(loaded),
        len(failed)
    )

    return loaded, failed

#END


# ==========================================
# PART 4 - START BOT
# ==========================================

if __name__ == "__main__":

    log.info("Starting Giftora Management")

    load_extensions()

    core.main()

#END
