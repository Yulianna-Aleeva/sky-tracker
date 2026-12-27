import json
import logging
import os
import sys
from configparser import ConfigParser
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# === Пути ===
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

FILE_PATH = os.getenv("FILE_PATH", str(DATA_DIR / "aeroplanes.json"))

# === Настройки ===
USER_SETTINGS_PATH = BASE_DIR / "user_settings.json"

with USER_SETTINGS_PATH.open(encoding="utf-8") as file:
    USER_SETTINGS = json.load(file)

# === Логирование ===
LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_LEVEL = logging.DEBUG
LOG_FORMAT = "%(asctime)s %(name)-12s %(levelname)-8s: %(message)s"
FILE_MODE = "w"
ENCODING = "utf-8"

for name in ("urllib3", "requests"):
    logging.getLogger(name).setLevel(logging.ERROR)


def get_logger(name_file: str) -> logging.Logger:
    """Создаёт отдельный лог-файл для каждого модуля."""
    module_name = name_file
    if module_name == "__main__":
        import inspect

        frame = inspect.stack()[1]
        file_path = Path(frame.filename)
        try:
            rel_path = file_path.relative_to(BASE_DIR)
            module_name = ".".join(rel_path.with_suffix("").parts)
        except ValueError:
            module_name = Path(sys.argv[0]).stem

    logger = logging.getLogger(module_name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.FileHandler(
            LOG_DIR / f"{module_name}.log",
            mode=FILE_MODE,
            encoding=ENCODING,
        )
        handler.setLevel(LOG_LEVEL)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)

    return logger


def get_db_config(filename: str = "database.ini", section: str = "postgresql") -> dict:
    """Читает настройки подключения к БД из файла ini или переменных окружения."""
    ini_path = BASE_DIR / filename
    parser = ConfigParser()
    parser.read(ini_path, encoding="utf-8")

    if parser.has_section(section):
        params = parser.items(section)
        return {param[0]: param[1] for param in params}

    if os.getenv("DB_HOST"):
        return {
            "host": os.environ["DB_HOST"],
            "database": os.environ.get("DB_NAME", "sky_tracker"),
            "user": os.environ.get("DB_USER", "postgres"),
            "password": os.environ.get("DB_PASSWORD", "postgres"),
            "port": os.environ.get("DB_PORT", "5432"),
        }

    raise Exception(f"Секция {section} не найдена в файле {ini_path}")
