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
    "marolinik",       # Marolinik (ежедневные отчёты со сборками и 3-6 фото)
    "nastena_k25",     # Записки ведьмы РР4 Nastena_k25 (6-9+ постов в день)
    "sirkazimir",      # Русская Рыбалка 4 ★ Sir Kazimir (активные отчёты с чистыми скриншотами)
    "psixgamerr4"      # Psix Game (периодические точки через API)
]

# Открытые каналы Telegram по РР4 для парсинга через публичное веб-зеркало (t.me/s/...):
TG_CHANNELS = [
    "rf4crazyft",          # Crazy F&T (~10.7 постов/день)
    "RussianFishRR4",      # ВСЕ Точки клёва РР4 (~12.4 постов/день)
    "Russian_FishRR4",     # Русская рыбалка Точки клёва (~9.1 постов/день)
    "RF4_Vkluchite_klev",  # Включите клёв! (~9.0 постов/день, каждый час)
    "hanzzo_rr4"           # Hanzzo RR4 (десятки свежих точек ежедневно)
]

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
    'nastena_k25', 'sirkazimir', 'hanzzo_rr4', 'русскаярыбалка4', 'рыбалка', 'точкиклева'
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
    """Генерирует чистый актуальный sitemap.xml только для канонических страниц."""
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://rr4spots.github.io/</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>hourly</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://rr4spots.github.io/policy.html</loc>
    <lastmod>2026-04-06T00:00:00Z</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>
  <url>
    <loc>https://rr4spots.github.io/terms.html</loc>
    <lastmod>2026-04-06T00:00:00Z</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>
</urlset>
"""
    with open(sitemap_file, "w", encoding="utf-8") as f:
        f.write(xml_content)
    print(f"Обновлён {sitemap_file} ({today_iso}).")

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
    text = re.sub(r'(?:t\.me|vk\.com|vk\.me|vk\.ru|max\.ru|rf4-map\.ru|rf4stat\.ru)\S*', '', text, flags=re.IGNORECASE)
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
    ]
    for pat in promo_patterns:
        text = re.sub(pat, '', text)

    stop_words = [
        "- Автор:", "Автор:", "ПРЕДЛОЖИТЬ ПОСТ", "ПОИСК ТОЧКИ", 
        "БОЛЬШЕ ТОЧЕК", "СПАСИБО", "Условия:", "ПРЕДЛОЖИТЬ", 
        "Понравился пост?", "Обновление игры"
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
    # Объединяем уникальные изображения (до 8 лучших фото)
    merged_images = []
    seen_imgs = set()
    for img in spot1.get('images', []):
        k = get_image_key(img)
        if k and k not in seen_imgs:
            seen_imgs.add(k)
            merged_images.append(img)
    for img in spot2.get('images', []):
        k = get_image_key(img)
        if k and k not in seen_imgs:
            seen_imgs.add(k)
            merged_images.append(img)
    merged_images = merged_images[:8]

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
                    # Полностью игнорируем любые точки rf4map и МитяйLive (огромные водяные знаки)
                    sid = str(spot.get('id', ''))
                    if not sid.startswith(('rf4map', 'mityailive', 'mut9iulive')):
                        old_spots[sid] = spot
            print(f"Загружено из базы: {len(old_spots)} старых точек (без rf4map и mityailive).")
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

    # --- Парсинг открытых Telegram каналов ---
    print("\n--- Парсинг открытых Telegram каналов ---")
    tg_chan_posts = 0
    tg_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    }

    for ch in TG_CHANNELS:
        print(f"Парсинг Telegram канала: {ch}")
        before_id = None
        for page_idx in range(4):
            try:
                time.sleep(1)
                tg_channel_url = f"https://t.me/s/{ch}" + (f"?before={before_id}" if before_id else "")
                resp = requests.get(tg_channel_url, headers=tg_headers, timeout=12)
                if not resp.ok:
                    print(f"[-] Ошибка загрузки {tg_channel_url}: HTTP {resp.status_code}")
                    break

                page_html = resp.text
                msg_blocks = re.split(r'<div class="tgme_widget_message_wrap', page_html)
                if len(msg_blocks) <= 1:
                    break

                min_msg_num = None
                all_seen = True

                for block in msg_blocks[1:]:
                    m_post = re.search(r'data-post="([^"]+)"', block)
                    if not m_post:
                        continue
                    raw_slug = m_post.group(1)
                    if '/' in raw_slug:
                        try:
                            num = int(raw_slug.rsplit('/', 1)[1])
                            if min_msg_num is None or num < min_msg_num:
                                min_msg_num = num
                        except ValueError:
                            pass

                    post_slug = raw_slug.replace('/', '_')
                    post_id = f"tg_{post_slug}"

                    m_time = re.search(r'<time datetime="([^"]+)"', block)
                    if m_time:
                        try:
                            iso_val = m_time.group(1).replace('Z', '+00:00')
                            dt = datetime.fromisoformat(iso_val)
                            timestamp = int(dt.timestamp())
                        except Exception:
                            timestamp = int(time.time())
                    else:
                        timestamp = int(time.time())

                    m_views = re.search(r'class="tgme_widget_message_views">([^<]+)<', block)
                    views_count = parse_tg_views(m_views.group(1)) if m_views else 150

                    if post_id in old_spots:
                        if timestamp > time.time() - 7 * 86400:
                            old_spots[post_id]["views"] = views_count
                        continue

                    all_seen = False

                    m_text = re.search(r'<div class="tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>', block, re.DOTALL)
                    if not m_text:
                        continue

                    raw_html_text = m_text.group(1)
                    raw_html_text = re.sub(r'<br\s*/?>', '\n', raw_html_text)
                    raw_html_text = re.sub(r'<[^>]+>', '', raw_html_text)
                    raw_text = html.unescape(raw_html_text).strip()
                    if not raw_text:
                        continue

                    # Фотографии: строго полноразмерные скриншоты постов (HD 1280px)
                    images_list = []
                    photo_wraps = re.findall(r'<(?:a|i)[^>]+class="[^"]*(?:tgme_widget_message_photo_wrap|tgme_widget_message_video_thumb)[^"]*"[^>]+>', block)
                    for wrap in photo_wraps:
                        m_url = re.search(r'background-image:url\([\'"]?(https?://[^\'")\s]+)[\'"]?\)', wrap)
                        if m_url and m_url.group(1) not in images_list:
                            images_list.append(m_url.group(1))

                    if not images_list:
                        raw_bg_imgs = re.findall(r'background-image:url\([\'"]?(https?://cdn[^\'")\s]+)[\'"]?\)', block)
                        for u in raw_bg_imgs:
                            if u not in images_list:
                                images_list.append(u)

                    spot = parse_post_to_spot(
                        post_id=post_id,
                        raw_text=raw_text,
                        timestamp=timestamp,
                        images_list=images_list,
                        likes=max(15, int(views_count * 0.04)),
                        views=views_count,
                    )
                    if spot:
                        old_spots[post_id] = spot
                        tg_chan_posts += 1

                if not min_msg_num or (page_idx > 0 and all_seen) or min_msg_num <= 1:
                    break
                before_id = min_msg_num

            except Exception as e:
                print(f"[-] Предупреждение парсинга Telegram ({ch}): {e}")
                break

    print(f"Всего добавлено новых точек из открытых Telegram каналов: {tg_chan_posts}")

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

    # Ограничиваем до 1000 самых свежих точек (~1 месяц по всем водоёмам) для быстрой загрузки с мобильных сетей
    clean_spots = clean_spots[:1000]

    with open(spots_file, 'w', encoding='utf-8') as f:
        json.dump(clean_spots, f, ensure_ascii=False, separators=(',', ':'))
        
    print(f"Готово! В базе {spots_file} сейчас {len(clean_spots)} уникальных точек.")

    write_clean_sitemap()

    try:
        import calculate_verified
        calculate_verified.calculate_verified()
    except Exception as e:
        print(f"Ошибка calculate_verified: {e}")

if __name__ == "__main__":
    parse_vk()
