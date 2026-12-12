from typing import Any

from psycopg2.extensions import cursor

from src.config import USER_SETTINGS, get_logger

logger = get_logger(__name__)


class DBSaver:
    """Класс для сохранения данных о самолетах и странах в СУБД."""

    def __init__(self, cur: cursor):
        self.cur = cur

    def create_tables(self) -> None:
        """Создаёт таблицы для стран и самолётов, если их нет."""
        logger.info("Удаление старых таблиц для применения новой структуры...")
        self.cur.execute("DROP TABLE IF EXISTS aeroplanes CASCADE;")
        self.cur.execute("DROP TABLE IF EXISTS countries CASCADE;")

        logger.info("Создание таблиц countries и aeroplanes в БД...")
        self.cur.execute("""
        CREATE TABLE IF NOT EXISTS countries (
            country_id SERIAL PRIMARY KEY,
            country_name VARCHAR(100) UNIQUE NOT NULL,
            lat NUMERIC,
            lon NUMERIC,
            lamin NUMERIC,
            lamax NUMERIC,
            lomin NUMERIC,
            lomax NUMERIC
        );
        """)
        self.cur.execute("""
        CREATE TABLE IF NOT EXISTS aeroplanes (
            icao24 VARCHAR(50) PRIMARY KEY,
            callsign VARCHAR(50),
            velocity NUMERIC,
            country_id INT REFERENCES countries(country_id) ON DELETE CASCADE
        );
        """)

    def populate_countries(self, api_adapter: Any) -> None:
        """Заполняет таблицу стран, используя ApiAdapter для получения bbox из Nominatim."""
        logger.info("Заполнение таблицы стран координатами через ApiAdapter (Nominatim)...")

        # Достаем списки стран и их готовые координаты из JSON
        countries_list = USER_SETTINGS.get("user_countries", [])

        for country in countries_list:
            # Вызываем метод из ApiAdapter, который возвращает [min_lat, max_lat, min_lon, max_lon
            bbox = api_adapter._get_coordinates(country)

            if bbox and len(bbox) == 4:
                min_lat, max_lat, min_lon, max_lon = bbox

                # Берем среднее значение диапазона lat и lon
                lat = (min_lat + max_lat) / 2
                lon = (min_lon + max_lon) / 2

                self.cur.execute(
                    """
                    INSERT INTO countries (country_name, lat, lon, lamin, lamax, lomin, lomax)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (country_name) DO NOTHING;
                    """,
                    (country, lat, lon, min_lat, max_lat, min_lon, max_lon),
                )
                logger.info(f"Страна {country} успешно добавлена с координатами bbox.")
            else:
                logger.warning(f"Не удалось получить координаты для страны: {country}")

    def update_aeroplanes_online(self, api_adapter: Any) -> None:
        """Загружает текущие самолеты из OpenSky по координатам стран и сохраняет в БД."""
        logger.info("Обновление данных о самолетах в воздухе по географическим зонам...")
        # Очищаем таблицу
        self.cur.execute("TRUNCATE TABLE aeroplanes;")

        self.cur.execute("SELECT country_name, country_id FROM countries;")
        countries_in_db = self.cur.fetchall()

        if not countries_in_db:
            logger.warning("В базе данных нет стран для проверки воздушного пространства!")
            return

        # Проходим по каждой стране
        for country_name, country_id in countries_in_db:
            logger.info(f"Запрос самолетов в небе над: {country_name}")
            states = api_adapter.get_aeroplanes(country_name)

            if not states:
                logger.info(f"В небе над {country_name} сейчас нет самолетов.")
                continue

            # Записываем самолеты, найденные в пространстве этой страны
            for state in states:
                icao24 = state[0]
                callsign = state[1].strip() if state[1] else "UNKNOWN"
                velocity = state[9] if state[9] is not None else 0

                self.cur.execute(
                    """
                    INSERT INTO aeroplanes (icao24, callsign, velocity, country_id)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (icao24) DO NOTHING;
                    """,
                    (icao24, callsign, velocity, country_id),
                )
