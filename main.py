import json
import time
from urllib.parse import urljoin

import psycopg2
import requests
from bs4 import BeautifulSoup

from crack import PgA_dbname, PgA_host, PgA_password, PgA_port, PgA_user

all_data = []


def my_first_bd():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36 Edg/146.0.0.0"
    }

    urls = [
        ("Кирпич", "https://www.strd.ru/kirpich/"),
        ("Блоки строительные", "https://www.strd.ru/bloki/"),
        ("ЖБИ", "https://gbi.strd.ru/"),
        ("Строительные смеси", "https://www.strd.ru/suhie_smesi/"),
        ("Кровельные материалы", "https://www.strd.ru/krovlya/"),
        ("Тротуарная плитка", "https://www.strd.ru/trotuarnaya_plitka/"),
        ("Металлочерепица", "https://www.strd.ru/metallocherepica/"),
        ("Водостоки", "https://www.strd.ru/vodostoki/"),
        ("Сайдинг, софиты", "https://www.strd.ru/sayding/"),
        ("Сэндвич-панели", "https://www.strd.ru/sendvich_paneli/"),
        ("Мансардные окна", "https://www.strd.ru/mansardnie_okna/"),
        ("Фасады", "https://www.strd.ru/fasadi/"),
        ("Поликарбонат", "https://www.strd.ru/polikarbonat/"),
        ("Металлопрокат", "https://www.strd.ru/metalloprokat/"),
        ("Заборы, калитки, ворота", "https://www.strd.ru/zabori/"),
        ("Листовые материалы", "https://www.strd.ru/listovye_materialy/"),
        ("Профнастил", "https://www.strd.ru/profnastil/"),
        ("Утеплитель, изоляция", "https://www.strd.ru/uteplitel/"),
        ("ДПК, пиломатериалы, фанера", "https://www.strd.ru/pilomateriali_fanera/"),
        ("Керамзит, песок, щебень", "https://www.strd.ru/sypuchie_materialy/"),
    ]
    global all_data
    all_data = []

    for category_name, url in urls:
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code != 200:
            print(f"Ошибка загрузки {url}.")
            continue

        soup = BeautifulSoup(response.content, "html.parser")
        oll_info = soup.find_all("div", class_="catalog-item")

        for info in oll_info:
            try:
                oll_title = info.find("span", class_="name-label")
                if oll_title:
                    title = oll_title.text.strip()
                else:
                    print("Нет названия")
                if not title:
                    continue

                oll_price = info.find("div", class_="price2")
                if oll_price:
                    price = oll_price.text.strip()
                else:
                    print("Цена не указана")
                if not price:
                    continue

                oll_code = info.find("div", class_="cat-prop-black f11px")
                if oll_code:
                    code = oll_code.text.strip()
                else:
                    print("Нет кода")
                if not code:
                    continue

                oll_link = info.find("a")
                href = (
                    oll_link["href"] if oll_link and oll_link.has_attr("href") else None
                )
                link = urljoin(url, href) if href else url

                all_data.append(
                    {
                        "Категория": category_name,
                        "Название": title,
                        "Цена": price,
                        "Код": code,
                        "Ссылка": link,
                    }
                )

            except AttributeError:
                continue

    with open("all_products.json", "w", encoding="UTF8") as file:
        json.dump(all_data, file, ensure_ascii=False, indent=2)

    print("✅ Загрузка завершена!")
    print(f"Всего товаров в файле: {len(all_data)}")


# ЗАПИСЬ В БД
# Создаем подключение
def connect_to_db():
    try:
        conn = psycopg2.connect(
            host=PgA_host,
            user=PgA_user,
            password=PgA_password,
            database=PgA_dbname,
            port=PgA_port,
        )
        print("✅ Успешное подключение к БД")
        return conn
    except psycopg2.Error as e:
        print(f"❌ Неудалось подключиться к БД: {e}")


# Создаем таблицу
def create_table(conn):
    try:
        with conn.cursor() as cur:
            cur.execute("""
                    CREATE TABLE IF NOT EXISTS strd_web_scrapping (
                        id SERIAL PRIMARY KEY,
                        category VARCHAR NOT NULL,
                        title VARCHAR NOT NULL,
                        price VARCHAR NOT NULL,
                        code VARCHAR NOT NULL,
                        link VARCHAR NOT NULL,
                        CONSTRAINT strd_link_unique UNIQUE (link)
                    );
                """)
            conn.commit()
            print("Таблица создана")
    except psycopg2.Error as r:
        print(f"Ошибка при создании таблицы: {r}")


# Запись в БД
def write_to_db(data):
    conn = connect_to_db()
    if not conn:
        print("❌ Не удалось подключиться к БД")
        return

    # Таблицу создавать не нужно каждый раз, но если ее нет - создаем
    create_table(conn)

    try:
        with conn.cursor() as cur:
            # 1. Запрашиваем текущие цены из БД для сравнения
            # Используем dict comprehension для быстрого поиска по ссылке
            cur.execute("SELECT link, price FROM strd_web_scrapping;")
            db_prices = {row[0]: row[1] for row in cur.fetchall()}

            # 2. Подготавливаем список для обновления и список сообщений
            messages = []
            data_to_upsert = []

            for item in data:
                link = item["Ссылка"]
                new_price = item["Цена"]
                old_price = db_prices.get(link)

                # Если товара нет в базе или цена изменилась
                if old_price is None or old_price != new_price:
                    data_to_upsert.append(item)
                    if old_price is None:
                        messages.append(f"➕ НОВИНКА: {item['Название']} - {new_price}")
                    else:
                        messages.append(
                            f"🔼 ИЗМЕНЕНИЕ ЦЕНЫ: {item['Название']} | Было: {old_price} | Стало: {new_price}"
                        )

            # 3. Если есть изменения, выполняем массовое обновление/вставку
            if data_to_upsert:
                insert_query = """
                    INSERT INTO strd_web_scrapping (category, title, price, code, link)
                    VALUES (%(Категория)s, %(Название)s, %(Цена)s, %(Код)s, %(Ссылка)s)
                    ON CONFLICT (link) DO UPDATE 
                        SET price = EXCLUDED.price,
                            category = EXCLUDED.category,
                            title = EXCLUDED.title,
                            code = EXCLUDED.code;
                """
                cur.executemany(insert_query, data_to_upsert)
                conn.commit()
                print(f"✅ Обновлено {len(data_to_upsert)} записей.")

                # 4. Выводим сообщения пользователю
                if messages:
                    print("\n📢 Сводка изменений:")
                    for msg in messages:
                        print(msg)
            else:
                print("ℹ️ Изменений цен не обнаружено.")

    except psycopg2.Error as t:
        conn.rollback()
        print(f"Ошибка при работе с таблицей: {t}")
    finally:
        conn.close()


if __name__ == "__main__":
    while True:
        my_first_bd()
        write_to_db(all_data)
        time.sleep(7200)
