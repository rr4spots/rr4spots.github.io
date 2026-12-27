import requests
import json
import re
import os
import time
import html
from datetime import datetime, timezone

VK_TOKEN = os.environ.get("VK_TOKEN")

# Список качественных активных групп ВК по РР4 (БЕЗ rf4map, без МитяйLive, без мертвых пабликов):
VK_GROUPS = [
    "rr4pepper",       # Перчик РР4 (крупнейшее активное сообщество)
    "pp4wikipedia",    # Википедия рыболова (148k+ участников, десятки постов в день)
    "rr4mestakleva",   # Места клёва РР4 (ежедневные отчёты)
    "rr4klevalka",     # Избранное | Точки клева рр4 (10.4k, чистые скрины)
    "proektrr",        # Проект РР (3.6k, чистые скрины)
    "rf4stat",         # rf4-stat (1.9k, чистые пользовательские отчёты)
    "marolinik",       # Marolinik (ежедневные отчёты со сборками и 3-6 фото)
    "nastena_k25",     # Записки ведьмы РР4 Nastena_k25 (6-9+ постов в день)
    "sirkazimir",      # Русская Рыбалка 4 ★ Sir Kazimir (активные отчёты с чистыми скриншотами)
    "club236326700",   # makko07 (активные задания/точки с чистыми скриншотами)
    "psixgamerr4"      # Psix Game (периодические точки через API)
]

# Открытые каналы Telegram отключены: cdn*.telesco.pe недоступен в РФ без VPN
TG_CHANNELS = []

BLOCKED_ID_PREFIXES = (
    "rf4map",
    "mityailive",
    "mut9iulive",
    "tg_rf4crazyft",
    "tg_russianfishrr4",
    "tg_russian_fishrr4",
    "tg_rf4_vkluchite_klev",
    "tg_hanzzo_rr4",
)

def filter_and_sort_images(images):
    """Удаляет недоступные в РФ ссылки Telegram CDN и ставит фото ВК (userapi.com) первыми."""
    clean = []
    seen = set()
    for u in (images or []):
        if not isinstance(u, str) or not u.startswith(("https://", "http://")):
            continue
        low = u.lower()
        if "telesco.pe" in low or "telegram.org" in low:
            continue
        if u not in seen:
            seen.add(u)
            clean.append(u)
    clean.sort(key=lambda u: 0 if ("userapi.com" in u.lower() or "vkuserphoto" in u.lower()) else 1)
    return clean[:8]

SPAM_WORDS = [
    "розыгрыш", "призовое место", "призовые места", "барахолка",
    "купить", "промокод", "скидка", "скидки", "купон",
    "портмоне", "кожа", "пошив", "доставка", "турнир", "кубок большого медведя",
    "новое видео:", "лайт аккаунт", "перезагрузка сервера",
    "профилактические работы", "технические работы", "праздничном стриме",
    "на стрим", "на стриме", "приглашают на стрим", "приглашают тебя на стрим",
    "стрим!", "erid:"
]

IGNORE_TAGS = {
    'трофей', 'фарм', 'гайд', 'сборка', 'вопрос', 'местаклева', 'рр4', 'rr4',
    'rf4', 'pp4', 'pp4farmtrof', 'rr4pepper', 'pp4wikipedia', 'psixgamerr4',
    'mut9iulive', 'mityailive', 'rf4crazyft', 'crazyft', 'rr4trophy',
    'russianfishrr4', 'russian_fishrr4', 'rf4_vkluchite_klev', 'marolinik',
    'nastena_k25', 'sirkazimir', 'hanzzo_rr4', 'rr4klevalka', 'proektrr',
    'rf4stat', 'club236326700', 'нг2027задания', 'русскаярыбалка4', 'рыбалка', 'точкиклева'
}

def parse_tg_views(val):
    if not val:
        return 0
    v = str(val).strip().upper()
    if v.endswith('K'):
        try: return int(float(v[:-1]) * 1000)
        except: return 0
    elif v.endswith('M'):
        try: return int(float(v[:-1]) * 1000000)
        except: return 0
    try:
        return int(v)
    except:
        return 0

def normalize_wb(name):
    if not name:
        return "Не указан"
    n = name.lower()
    if "комарин" in n: return "оз. Комариное"
    if "лосин" in n: return "оз. Лосиное"
    if "вьюн" in n: return "р. Вьюнок"
    if "острог" in n: return "оз. Старый Острог"
    if "бела" in n or "белая" in n or "белой" in n: return "р. Белая"
    if "куори" in n: return "оз. Куори"
    if "медн" in n: return "оз. Медное"
    if "медвеж" in n: return "оз. Медвежье"
    if "волхов" in n: return "р. Волхов"
    if "донец" in n or "донц" in n: return "р. Северский Донец"
    if "сура" in n or "суру" in n or "суре" in n or "суры" in n: return "р. Сура"
    if "архипелаг" in n: return "Ладожский архипелаг"
    if "ладожск" in n or "ладог" in n: return "Ладожское оз."
    if "янтар" in n: return "оз. Янтарное"
    if "ахтуб" in n: return "р. Ахтуба"
    if "тунгус" in n: return "р. Нижняя Тунгуска"
    if "норвеж" in n or "море" in n or "банка" in n: return "Норвежское море"
    if "яма" in n or "яму" in n or "яме" in n: return "р. Яма"
    return "Не указан"

def detect_waterbody(raw_text):
    """Определяет водоём по явному полю, хэштегам или упоминанию в тексте."""
    if not raw_text:
        return "Не указан"

    # 1. Явное указание в полях Водоём / Локация / Карта
    wb_match = re.search(r'(?:Водо[её]м|Локация|Карта)\s*[:\-–]\s*([^|\n\r]+)', raw_text, re.IGNORECASE)
    if wb_match:
        wb_temp = re.sub(r'@[a-zA-Z0-9_]+', '', wb_match.group(1))
        wb_temp = re.sub(r'#[a-zA-Zа-яА-ЯёЁ0-9_]+', '', wb_temp).strip()
        if wb_temp and wb_temp != "-" and len(wb_temp) > 1 and not any(x in wb_temp.lower() for x in ["водоем", "не указан"]):
            norm = normalize_wb(wb_temp)
            if norm != "Не указан":
                return norm

    # 2. Хэштеги (проверяем каждый тег, не останавливаясь на #щука или #карп)
    tags = re.findall(r'#([a-zа-яё0-9_]+)', raw_text.lower())
    for tag in tags:
        clean_tag = tag.replace('rf4_', '').replace('pp4_', '').replace('rr4_', '')
        if clean_tag == 'остро':
            return "оз. Старый Острог"
        if clean_tag not in IGNORE_TAGS:
            norm = normalize_wb(clean_tag)
            if norm != "Не указан":
                return norm

    # 3. Запасной поиск по тексту поста (без ссылок и @упоминаний)
    text_low = re.sub(r'https?://\S+|@[a-zA-Z0-9_]+', ' ', raw_text).lower()
    text_patterns = [
        (r'комарин', "оз. Комариное"),
        (r'лосин', "оз. Лосиное"),
        (r'вьюн', "р. Вьюнок"),
        (r'острог', "оз. Старый Острог"),
        (r'(?:р\.?\s*|река\s+|оз\.?\s*)бел(?:ая|ой|ую)', "р. Белая"),
        (r'куори', "оз. Куори"),
        (r'медн(?:ое|ом|ого|ому)', "оз. Медное"),
        (r'медвеж', "оз. Медвежье"),
        (r'волхов', "р. Волхов"),
        (r'(?:северск\w*\s+дон[ец]|(?:\b|на\s+|р\.?\s*)дон(?:ец|ца|це|цу)\b)', "р. Северский Донец"),
        (r'(?:(?:\b|на\s+|р\.?\s*)сур[аеуы]\b)', "р. Сура"),
        (r'архипелаг', "Ладожский архипелаг"),
        (r'(?:ладожск|(?:\b|на\s+)ладог[аеуи]\b)', "Ладожское оз."),
        (r'янтар', "оз. Янтарное"),
        (r'ахтуб', "р. Ахтуба"),
        (r'тунгус', "р. Нижняя Тунгуска"),
        (r'(?:норвеж\w*|норвег\w*|(?:\b|на\s+)банк[аеу]\s+\d+|\d+\s+банка\b)', "Норвежское море"),
        (r'(?:(?:р\.?\s*|река\s+)ям[аеуы]\b)', "р. Яма"),
    ]
    for pat, wb_val in text_patterns:
        if re.search(pat, text_low):
            return wb_val

    return "Не указан"

def extract_coordinates(raw_text, waterbody_name):
    """Извлекает координаты X:Y, квадрат или банку/яму для морских карт."""
    if not raw_text:
        return None

    labeled_coords = re.search(r'(?:точка|координаты|коры|коорд|[📍📌🚩])\s*[:\-–]?\s*(\d{1,3}(?:\s*[\.:\-;]\s*|\s+)\d{1,3})', raw_text, re.IGNORECASE)
    square_match = re.search(r'Квадрат\s*[:\-–]?\s*([A-ZА-Я0-9\-]+)', raw_text, re.IGNORECASE)
    coords_match = re.search(r'\b(\d{1,3}\s*[:\-;]\s*\d{1,3})\b', raw_text)
    dot_coords_match = re.search(r'\b(\d{2,3})\.(\d{2,3})\b', raw_text)

    coordinates = None
    if labeled_coords:
        coordinates = re.sub(r'[\s\.:;\-]+', ':', labeled_coords.group(1).strip())
    elif square_match:
        coordinates = square_match.group(1).strip()
    elif coords_match:
        end_idx = coords_match.end()
        following_text = raw_text[end_idx:end_idx+20].lower()
        if any(w in following_text for w in ['серебр', 'монет', 'мест', 'дней', 'сек', 'мин', 'час', 'уровн', 'руб', 'мск']):
            return None
        coordinates = re.sub(r'\s*[:\-;]\s*', ':', coords_match.group(1).strip())
    elif dot_coords_match:
        end_idx = dot_coords_match.end()
        following_text = raw_text[end_idx:end_idx+15].lower()
        if any(w in following_text for w in ['кг', 'гр', 'г ', 'см', 'м ', 'сер', 'руб', 'мин', 'час']):
            return None
        coordinates = f"{dot_coords_match.group(1)}:{dot_coords_match.group(2)}"
    elif waterbody_name in ("Норвежское море", "Ладожский архипелаг"):
        sea_match = re.search(r'(?:(\d{2,3})\s*(?:м\s*)?(банка|яма)|(банка|яма)\s*(\d{2,3})\s*м?)', raw_text, re.IGNORECASE)
        if sea_match:
            if sea_match.group(1):
                coordinates = f"{sea_match.group(1)} {sea_match.group(2).lower()}"
            else:
                coordinates = f"{sea_match.group(3).capitalize()} {sea_match.group(4)}м"
        else:
            return None
    else:
        return None

    m_coord = re.match(r'^(\d+):(\d+)$', coordinates)
    if m_coord:
        cx, cy = int(m_coord.group(1)), int(m_coord.group(2))
        if cx > 450 or cy > 650 or (cx < 10 and cy < 10):
            return None

    return coordinates

def parse_post_to_spot(post_id, raw_text, timestamp, images_list, likes, views):
    """Преобразует сырой пост ВК или Telegram в нормализованную карточку точки."""
    if not raw_text:
        return None

    clean_description = clean_text(raw_text)
    lower_clean_text = clean_description.lower()

    if any(word in lower_clean_text for word in SPAM_WORDS):
        return None

    waterbody_name = detect_waterbody(raw_text)
    if waterbody_name == "Не указан":
        return None

    coordinates = extract_coordinates(raw_text, waterbody_name)
    if not coordinates:
        return None

    hashtags_text = " ".join(re.findall(r'#[a-zA-Zа-яА-ЯёЁ0-9_]+', raw_text))
    tag_source_text = f"{lower_clean_text} {hashtags_text.lower()}"

    spot_tag = "Обычная"
    if any(word in tag_source_text for word in ["трофей", "троф", "трофе", "синяк", "синь", "голуб", "голубая", "звезд", "звёзд", "⭐"]):
        spot_tag = "Трофей"
    elif any(word in tag_source_text for word in ["фарм", "фар"]):
        spot_tag = "Фарм"
    elif any(word in tag_source_text for word in ["высед", "высе", "высиж"]):
        spot_tag = "Высед"

    return {
        "id": post_id,
        "timestamp": timestamp,
        "date": datetime.fromtimestamp(timestamp).strftime('%d.%m.%Y'),
        "waterbody": waterbody_name,
        "tag": spot_tag,
        "coordinates": coordinates,
        "description": clean_description,
        "images": images_list[:8],
        "likes": likes,
        "views": views
    }

def write_clean_sitemap(sitemap_file="sitemap.xml"):
    """Генерирует актуальный sitemap.xml для главной, страниц водоёмов и правовых страниц."""
    import generate_pages
    generate_pages.write_full_sitemap(sitemap_file)

def norm_coords(c):
    if not c:
        return ""
    c = str(c).strip()
    m = re.search(r'(\d{1,3})\s*[:\-]\s*(\d{1,3})', c)
    if m:
        return f"{m.group(1)}:{m.group(2)}"
    return re.sub(r'\s+', ' ', c).lower()

def clean_text(text):
    if not text:
        return ""
    # Удаляем любые внешние ссылки, каналы и домены
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'(?:t\.me|vk\.com|vk\.me|vk\.ru|max\.ru|rf4-map\.ru|rf4stat\.ru|rf4-stat\.ru)\S*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'@[a-zA-Z0-9_]+', '', text)
    text = re.sub(r'#[a-zA-Zа-яА-ЯёЁ0-9_]+', '', text)
    text = re.sub(r'[─—–\-]{3,}', '', text)

    promo_patterns = [
        r'(?i)наш\s+(?:telegram|тг|канал|паблик|сайт|дискорд|discord)[^\n\r]*',
        r'(?i)источник[^\n\r]*',
        r'(?i)поделиться\s+точкой[^\n\r]*',
        r'(?i)сайт с полезной информацией[^\n\r]*',
        r'(?i)вся информация по рр4[^\n\r]*',
        r'(?i)подписывайтесь[^\n\r]*',
        r'(?i)правила публикации[^\n\r]*',
        r'(?i)беседка группы[^\n\r]*',
        r'(?i)добавить пост[^\n\r]*',
        r'(?i)понравился пост[^\n\r]*',
        r'(?i)бот для поиска[^\n\r]*',
        r'(?i)все точки в тг[^\n\r]*',
        r'(?i)предложить пост[^\n\r]*',
        r'(?i)поиск точки[^\n\r]*',
        r'(?i)больше точек[^\n\r]*',
        r'(?i)наша беседа[^\n\r]*',
        r'(?i)чат рыболовов[^\n\r]*',
        r'(?i)розыгрыш[^\n\r]*',
        r'(?i)за каждый ваш правильно оформленный пост[^\n\r]*',
        r'(?i)правила в закрепленном посте[^\n\r]*',
        r'(?i)вк группа с точками клева[^\n\r]*',
        r'(?i)русская рыбалка 4\s*/\s*точки кл[её]ва\s*/\s*makko07[^\n\r]*',
        r'(?i)рр4\s*/\s*вся инфа\s*/\s*makko07[^\n\r]*',
        r'(?i)чат\s*/\s*русская рыбалка 4\s*/\s*makko07[^\n\r]*',
        r'(?i)от\s+сергея\s+колчина[^\n\r]*',
    ]
    for pat in promo_patterns:
        text = re.sub(pat, '', text)

    stop_words = [
        "- Автор:", "Автор:", "ПРЕДЛОЖИТЬ ПОСТ", "ПОИСК ТОЧКИ",
        "БОЛЬШЕ ТОЧЕК", "СПАСИБО", "Условия:", "ПРЕДЛОЖИТЬ",
        "Понравился пост?", "Обновление игры", "❗️❗️❗️❗️❗️Внимание"
    ]
    for word in stop_words:
        if word in text:
            text = text.split(word)[0]

    text = re.sub(r'Водо[её]м:\s*-\s*', '', text)
    text = re.sub(r'^[ :—\-|]+', '', text)
    text = text.replace('|  |', '|').replace('| - |', '|').replace('-  -', '-').strip(' |-\n\r')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def extract_fish(text, display_fish=""):
    if display_fish and isinstance(display_fish, str):
        return display_fish.strip().lower()
    if not text:
        return ""
    cleaned = text.replace('\ufe0f', '').replace('\u200d', '')
    m = re.search(r'Рыба\s*[:\-–]?\s*([A-Za-zА-Яа-яЁё\s,]+?)(?=[-\n\r📌🎣💧📝]|Координаты|Квадрат|$)', cleaned, re.IGNORECASE)
    if m:
        val = m.group(1).strip().strip(':-, ')
        if 1 < len(val) < 80:
            return val.lower()
    m2 = re.search(r'[⭐👑🐟🦈🐠]\s*([A-Za-zА-Яа-яЁё\s,]+?)(?=[-\n\r📌🎣💧📝]|Координаты|$)', cleaned)
    if m2:
        val = m2.group(1).strip().strip(':-, ')
        if 1 < len(val) < 80 and not any(w in val.lower() for w in ['фарм', 'точка', 'водоем']):
            return val.lower()
    return ""

def text_signature(text):
    if not text:
        return set()
    cleaned = re.sub(r'[^a-zA-Zа-яА-ЯёЁ0-9\s]', ' ', text.lower())
    stop = {'в', 'на', 'с', 'по', 'за', 'и', 'для', 'из', 'от', 'до', 'не', 'озеро', 'река', 'точка', 'водоем', 'рр4', 'rf4', 'нормальная', 'температура', 'воды', 'координаты', 'клипса', 'квадрат'}
    return {w for w in cleaned.split() if len(w) > 2 and w not in stop}

def text_similarity(t1, t2):
    s1, s2 = text_signature(t1), text_signature(t2)
    if not s1 or not s2:
        return 0.0
    inter = s1 & s2
    min_len = min(len(s1), len(s2))
    return len(inter) / min_len if min_len > 0 else 0.0

def get_image_key(url):
    if not url:
        return ""
    u = re.sub(r'\?.*$', '', url)
    parts = u.rstrip('/').split('/')
    return parts[-1] if parts else u

def merge_two_spots(spot1, spot2):
    # Объединяем уникальные рабочие изображения (без Telegram CDN, до 8 лучших фото)
    merged_images = []
    seen_imgs = set()
    for img in filter_and_sort_images(list(spot1.get('images', [])) + list(spot2.get('images', []))):
        k = get_image_key(img)
        if k and k not in seen_imgs:
            seen_imgs.add(k)
            merged_images.append(img)
    merged_images = filter_and_sort_images(merged_images)

    # Выбираем более полное описание
    d1 = spot1.get('description', '').strip()
    d2 = spot2.get('description', '').strip()
    merged_desc = d1 if len(d1) >= len(d2) else d2

    # Лайки и просмотры: берём максимум
    merged_likes = max(spot1.get('likes', 0), spot2.get('likes', 0))
    merged_views = max(spot1.get('views', 0), spot2.get('views', 0))

    # Тег: сохраняем более ценный
    tags = [spot1.get('tag'), spot2.get('tag')]
    if 'Трофей' in tags: merged_tag = 'Трофей'
    elif 'Фарм' in tags: merged_tag = 'Фарм'
    elif 'Высед' in tags: merged_tag = 'Высед'
    else: merged_tag = spot1.get('tag') or 'Обычная'

    primary = spot1 if len(d1) >= len(d2) else spot2

    return {
        "id": primary.get('id'),
        "timestamp": max(spot1.get('timestamp', 0), spot2.get('timestamp', 0)),
        "date": primary.get('date') or spot2.get('date'),
        "waterbody": primary.get('waterbody'),
        "tag": merged_tag,
        "coordinates": primary.get('coordinates'),
        "description": merged_desc,
        "images": merged_images,
        "likes": merged_likes,
        "views": merged_views
    }

def deduplicate_all_spots(spots_list):
    from collections import defaultdict
    groups = defaultdict(list)
    for s in spots_list:
        wb = normalize_wb(s.get('waterbody'))
        c = norm_coords(s.get('coordinates'))
        groups[(wb, c)].append(s)

    merged_total = 0
    clean_spots = []

    for key, spot_group in groups.items():
        if len(spot_group) == 1:
            clean_spots.append(spot_group[0])
            continue

        cluster = []
        for s in spot_group:
            matched = False
            t_s = s.get('timestamp', 0)
            fish_s = extract_fish(s.get('description', ''))

            for idx, existing in enumerate(cluster):
                t_e = existing.get('timestamp', 0)
                time_diff = abs(t_s - t_e)

                # Если посты опубликованы в пределах 48 часов
                if time_diff <= 172800:
                    fish_e = extract_fish(existing.get('description', ''))
                    sim = text_similarity(s.get('description', ''), existing.get('description', ''))
                    fish_match = bool(fish_s and fish_e and (fish_s in fish_e or fish_e in fish_s))
                    image_overlap = bool(set(get_image_key(img) for img in s.get('images', [])) & set(get_image_key(img) for img in existing.get('images', [])))

                    if fish_match or sim >= 0.40 or image_overlap:
                        cluster[idx] = merge_two_spots(existing, s)
                        matched = True
                        merged_total += 1
                        break
            if not matched:
                cluster.append(s)
        clean_spots.extend(cluster)

    print(f"[Дедупликация] Объединено повторных постов: {merged_total}. Уникальных точек: {len(clean_spots)}")
    return clean_spots

def parse_vk():
    spots_file = 'spots.json'
    old_spots = {}
    if os.path.exists(spots_file):
        try:
            with open(spots_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for spot in data:
                    # Игнорируем rf4map, МитяйLive и спарсенные Telegram-каналы (cdn*.telesco.pe недоступен в РФ)
                    sid = str(spot.get('id', ''))
                    if sid.lower().startswith(BLOCKED_ID_PREFIXES):
                        continue
                    imgs = filter_and_sort_images(spot.get('images', []))
                    if not imgs:
                        continue
                    spot['images'] = imgs
                    old_spots[sid] = spot
            print(f"Загружено из базы: {len(old_spots)} чистых точек (без rf4map, mityailive и ТГ-каналов).")
        except Exception as e:
            print(f"Ошибка чтения старой базы: {e}")

    print("Подключаемся к VKontakte...")
    new_posts_found = 0
    if not VK_TOKEN:
        print("Предупреждение: Токен ВК не найден, парсинг ВК пропущен.")
    else:
        url = "https://api.vk.com/method/wall.get"
        for group in VK_GROUPS:
            print(f"\n--- Парсинг группы: {group} ---")
            for offset in [0, 100, 200]:
                try:
                    time.sleep(1)  # Пауза 1 сек, чтобы не срабатывал Flood control ВК
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
                    }
                    params = {
                        "domain": group, 
                        "count": 100,
                        "offset": offset,
                        "access_token": VK_TOKEN,  
                        "v": "5.193"               
                    }
                    response = requests.get(url, params=params, headers=headers, timeout=15).json()

                    if "error" in response:
                        print(f"[-] Ошибка ВК ({group}): {response['error']['error_msg']}")
                        break

                    for post in response.get("response", {}).get("items", []):
                        post_id = f"{group}_{post.get('id')}"
                        
                        if post_id in old_spots:
                            if post.get("date", 0) > time.time() - 7 * 86400:
                                old_spots[post_id]["likes"] = post.get("likes", {}).get("count", 0)
                                old_spots[post_id]["views"] = post.get("views", {}).get("count", 0)
                            continue

                        raw_text = post.get("text", "")
                        if not raw_text:
                            continue

                        images_list = []
                        for att in post.get("attachments", []):
                            if att.get("type") == "photo":
                                sizes = att["photo"]["sizes"]
                                best_photo = max(sizes, key=lambda x: x["width"])
                                images_list.append(best_photo["url"])

                        spot = parse_post_to_spot(
                            post_id=post_id,
                            raw_text=raw_text,
                            timestamp=post.get("date", 0),
                            images_list=images_list,
                            likes=post.get("likes", {}).get("count", 0),
                            views=post.get("views", {}).get("count", 0),
                        )
                        if spot:
                            old_spots[post_id] = spot
                            new_posts_found += 1
                        
                except Exception as e:
                    print(f"Ошибка парсинга VK ({group}): {e}")
                    
        print(f"\nВсего добавлено новых точек из ВК: {new_posts_found}")

    # --- Парсинг открытых Telegram каналов отключён (telesco.pe недоступен в РФ) ---
    if TG_CHANNELS:
        print("\n--- Парсинг открытых Telegram каналов ---")
        print(f"Каналов в очереди: {len(TG_CHANNELS)}")

    # --- Загрузка одобренных точек от пользователей из Telegram бота (@rr4spotsbot) ---
    print("\n--- Загрузка точек из Telegram бота (@rr4spotsbot) ---")
    tg_points_found = 0
    try:
        tg_url = "https://rf4-spots.pronk211rf4.workers.dev/api/points"
        tg_resp = requests.get(tg_url, timeout=15)
        if tg_resp.ok:
            tg_data = tg_resp.json().get("points", [])
            for pt in tg_data:
                coords = str(pt.get('coordinates') or '').strip()
                if pt.get('id') in ['8c5c9204bbee', 'feef46abbe17', '0ebfa0d0f760'] or not coords or coords == '1' or ':' not in coords:
                    continue  # Игнорируем тестовые точки без координат
                spot_id = f"tg_{pt['id']}"
                if spot_id not in old_spots:
                    ts = int(time.time())
                    date_str = datetime.now().strftime("%d.%m.%Y")
                    if pt.get("approved_at"):
                        try:
                            clean_iso = pt["approved_at"].split(".")[0]
                            dt = datetime.strptime(clean_iso, "%Y-%m-%dT%H:%M:%S")
                            ts = int(dt.timestamp())
                            date_str = dt.strftime("%d.%m.%Y")
                        except Exception:
                            pass

                    clean_wb = normalize_wb(pt.get("waterbody", ""))
                    goal_text = pt.get("goal_label") or pt.get("goal") or "Трофей"
                    if goal_text == "trophy": goal_text = "Трофей"
                    elif goal_text == "farm": goal_text = "Фарм"
                    elif goal_text == "spawn": goal_text = "Высед"

                    desc = clean_text(pt.get("site_text") or pt.get("description", ""))

                    old_spots[spot_id] = {
                        "id": spot_id,
                        "timestamp": ts,
                        "date": date_str,
                        "waterbody": clean_wb,
                        "tag": goal_text,
                        "coordinates": pt.get("coordinates", ""),
                        "description": desc,
                        "images": pt.get("photos", []),
                        "likes": 50,
                        "views": 200
                    }
                    tg_points_found += 1
            print(f"Добавлено новых точек из Telegram: {tg_points_found}")
        else:
            print(f"Ошибка обращения к API бота: HTTP {tg_resp.status_code}")
    except Exception as e:
        print(f"Ошибка загрузки точек бота: {e}")

    # Запускаем дедупликацию постов (склеиваем повторяющиеся отчеты из разных групп)
    all_spots_raw = list(old_spots.values())
    clean_spots = deduplicate_all_spots(all_spots_raw)

    # Нормализуем дату строго из timestamp для 100% хронологической точности
    for s in clean_spots:
        ts = int(s.get('timestamp') or 0)
        if ts > 0:
            s['date'] = datetime.fromtimestamp(ts).strftime('%d.%m.%Y')

    # Строгая сортировка по timestamp убыванию (самые свежие даты всегда сверху)
    clean_spots.sort(key=lambda x: (int(x.get('timestamp') or 0)), reverse=True)

    # Финальная зачистка картинок от Telegram CDN и точек без рабочих фото
    final_spots = []
    for s in clean_spots:
        imgs = filter_and_sort_images(s.get('images', []))
        if not imgs:
            continue
        s['images'] = imgs
        final_spots.append(s)

    # Ограничиваем до 1000 самых свежих точек (~1 месяц по всем водоёмам) для быстрой загрузки с мобильных сетей
    clean_spots = final_spots[:1000]

    with open(spots_file, 'w', encoding='utf-8') as f:
        json.dump(clean_spots, f, ensure_ascii=False, separators=(',', ':'))
        
    print(f"Готово! В базе {spots_file} сейчас {len(clean_spots)} уникальных точек с рабочими фото.")

    try:
        import generate_pages
        generate_pages.generate_waterbody_pages(clean_spots)
        generate_pages.write_full_sitemap()
    except Exception as e:
        print(f"Ошибка generate_pages: {e}")

    try:
        import calculate_verified
        calculate_verified.calculate_verified()
    except Exception as e:
        print(f"Ошибка calculate_verified: {e}")

if __name__ == "__main__":
    parse_vk()
