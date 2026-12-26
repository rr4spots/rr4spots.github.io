import html
import json
import os
from datetime import datetime, timezone

SITE_URL = "https://rr4spots.github.io"
MAX_SPOTS_PER_PAGE = 36

# (каноническое название в spots.json, slug для файла, предложный/родительный вариант для SEO-заголовков)
WATERBODIES = [
    ("оз. Комариное", "komarinoe", "озере Комариное"),
    ("оз. Лосиное", "losinoe", "озере Лосиное"),
    ("р. Вьюнок", "vyunok", "реке Вьюнок"),
    ("оз. Старый Острог", "stary-ostrog", "озере Старый Острог"),
    ("р. Белая", "belaya", "реке Белая"),
    ("оз. Куори", "kuori", "озере Куори"),
    ("оз. Медвежье", "medvezhye", "озере Медвежье"),
    ("р. Волхов", "volhov", "реке Волхов"),
    ("р. Северский Донец", "seversky-donets", "реке Северский Донец"),
    ("р. Сура", "sura", "реке Сура"),
    ("Ладожское оз.", "ladozhskoe", "Ладожском озере"),
    ("оз. Янтарное", "yantarnoe", "озере Янтарное"),
    ("Ладожский архипелаг", "ladozhsky-arkhipelag", "Ладожском архипелаге"),
    ("р. Ахтуба", "ahtuba", "реке Ахтуба"),
    ("оз. Медное", "mednoe", "озере Медное"),
    ("р. Нижняя Тунгуска", "nizhnyaya-tunguska", "реке Нижняя Тунгуска"),
    ("р. Яма", "yama", "реке Яма"),
    ("Норвежское море", "norvezhskoe-more", "Норвежском море"),
]

WATERBODY_SLUG_MAP = {name: slug for name, slug, _ in WATERBODIES}


def _is_safe_http(url):
    return isinstance(url, str) and url.startswith(("https://", "http://"))


def _clean_images_for_ru(images):
    valid = [
        u for u in (images or [])
        if _is_safe_http(u) and "telesco.pe" not in u.lower() and "telegram.org" not in u.lower()
    ]
    valid.sort(key=lambda u: 0 if ("userapi.com" in u.lower() or "vkuserphoto" in u.lower()) else 1)
    return valid


def _trim_desc(text, limit=180):
    t = " ".join(str(text or "").split())
    if len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def _build_cards_html(wb_name, wb_spots):
    if not wb_spots:
        return '<div class="empty-box">Пока нет свежих отчётов с этого водоёма — загляните чуть позже или посмотрите <a href="../">все точки клёва РР4</a>.</div>'

    chunks = []
    for s in wb_spots[:MAX_SPOTS_PER_PAGE]:
        ts = html.escape(str(s.get("timestamp", "")))
        coords = html.escape(str(s.get("coordinates", "")))
        date_str = html.escape(str(s.get("date", "")))
        tag = html.escape(str(s.get("tag") or "Обычная"))
        desc = html.escape(_trim_desc(s.get("description", "")))
        imgs = _clean_images_for_ru(s.get("images"))
        if imgs:
            img_src = html.escape(imgs[0])
            alt_text = html.escape(f"Точка клёва {wb_name} {s.get('coordinates', '')}")
            media_html = (
                f'<img src="{img_src}" alt="{alt_text}" class="preview-img" '
                f'loading="lazy" decoding="async" '
                f'onerror="this.outerHTML=\'<div class=&quot;no-photo&quot;>Фото недоступно</div>\'">'
            )
        else:
            media_html = '<div class="no-photo">Нет фото</div>'

        chunks.append(
            f'<a class="spot-card" href="../?spot={ts}">'
            f'<div class="image-container">{media_html}<span class="date-badge">{date_str}</span></div>'
            f'<div class="info-row"><span class="info-label">Цель:</span> <span class="tag-val">{tag}</span></div>'
            f'<div class="info-row"><span class="info-label">Точка:</span> <span class="info-coords">{coords}</span></div>'
            f'<p class="card-desc">{desc}</p>'
            f'</a>'
        )
    return "\n".join(chunks)


def _render_page_html(wb_name, slug, loc_phrase, wb_spots, updated_str):
    page_url = f"{SITE_URL}/vodoemy/{slug}.html"
    count = len(wb_spots)
    sample_coords = ", ".join(dict.fromkeys(str(s.get("coordinates", "")) for s in wb_spots[:5] if s.get("coordinates")))
    title = f"Точки клёва {wb_name} (РР4) — координаты, наживки | RR4 Spots"
    desc_plain = (
        f"Актуальные точки клёва на {loc_phrase} в Русской Рыбалке 4 (РР4). "
        f"Свежих отчётов: {count}"
        + (f". Популярные координаты: {sample_coords}." if sample_coords else ".")
        + " Клипсы, сборки, наживки и скриншоты."
    )
    cards_html = _build_cards_html(wb_name, wb_spots)

    other_links = "\n".join(
        f'<a class="wb-chip{" active" if other_slug == slug else ""}" href="{other_slug}.html">{html.escape(other_name)}</a>'
        for other_name, other_slug, _ in WATERBODIES
    )

    ld_obj = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "url": page_url,
                "name": title,
                "description": desc_plain,
                "inLanguage": "ru",
                "isPartOf": {"@id": f"{SITE_URL}/#website"},
                "about": {"@type": "VideoGame", "name": "Русская Рыбалка 4"},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Точки клёва РР4", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": wb_name, "item": page_url},
                ],
            },
        ],
    }
    ld_json = json.dumps(ld_obj, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(title)}</title>
    <meta name="description" content="{html.escape(desc_plain)}">
    <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
    <meta name="theme-color" content="#080a12">
    <link rel="canonical" href="{page_url}">
    <link rel="icon" type="image/png" href="../favicon.png">
    <meta property="og:type" content="website">
    <meta property="og:url" content="{page_url}">
    <meta property="og:site_name" content="RR4 Spots">
    <meta property="og:locale" content="ru_RU">
    <meta property="og:title" content="{html.escape(title)}">
    <meta property="og:description" content="{html.escape(desc_plain)}">
    <meta property="og:image" content="{SITE_URL}/assets/og-cover.png">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{html.escape(title)}">
    <meta name="twitter:description" content="{html.escape(desc_plain)}">
    <meta name="twitter:image" content="{SITE_URL}/assets/og-cover.png">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap" rel="stylesheet">
    <script type="application/ld+json">{ld_json}</script>
    <script type="text/javascript">
        (function(m,e,t,r,i,k,a){{
            m[i]=m[i]||function(){{(m[i].a=m[i].a||[]).push(arguments)}};
            m[i].l=1*new Date();
            for (var j = 0; j < document.scripts.length; j++) {{if (document.scripts[j].src === r) {{ return; }}}}
            k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)
        }})(window, document,'script','https://mc.yandex.ru/metrika/tag.js?id=108304864', 'ym');
        ym(108304864, 'init', {{ssr:true, webvisor:true, clickmap:true, ecommerce:"dataLayer", referrer: document.referrer, url: location.href, accurateTrackBounce:true, trackLinks:true}});
    </script>
    <style>
        body {{
            font-family: 'Inter', system-ui, sans-serif;
            background-color: #080a12;
            color: #ffffff;
            margin: 0;
            padding: 0;
            overflow-x: hidden;
            background-image:
                radial-gradient(ellipse at 20% 20%, rgba(91, 97, 255, 0.08) 0%, transparent 50%),
                radial-gradient(ellipse at 80% 70%, rgba(91, 97, 255, 0.05) 0%, transparent 50%);
            background-attachment: fixed;
        }}
        .navbar {{
            display: flex; justify-content: space-between; align-items: center;
            padding: 14px 30px; background: rgba(8, 10, 18, 0.55);
            backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            position: sticky; top: 0; z-index: 100; gap: 12px;
        }}
        .logo {{ font-size: 1.35em; font-weight: 800; color: #fff; text-decoration: none; }}
        .logo span {{ color: #5b61ff; }}
        .nav-btn {{
            display: inline-flex; align-items: center; gap: 6px;
            background: rgba(255, 255, 255, 0.04); color: #d1d3d8;
            padding: 9px 16px; border-radius: 30px; font-weight: 600; font-size: 0.9em;
            text-decoration: none; border: 1px solid rgba(255, 255, 255, 0.08);
            transition: 0.2s; white-space: nowrap;
        }}
        .nav-btn:hover {{ background: rgba(91, 97, 255, 0.16); color: #fff; border-color: rgba(91, 97, 255, 0.35); }}
        .hero {{ text-align: center; padding: 38px 20px 20px; max-width: 1000px; margin: 0 auto; }}
        .breadcrumbs {{ font-size: 0.85em; color: #8a8d98; margin-bottom: 12px; }}
        .breadcrumbs a {{ color: #8f95ff; text-decoration: none; }}
        .hero h1 {{ font-size: 2.6em; margin: 0 0 10px; font-weight: 800; line-height: 1.15; }}
        .hero h1 span {{ color: #5b61ff; }}
        .hero-sub {{ color: #9ca0ad; font-size: 1em; margin: 0; }}
        .wb-nav {{
            display: flex; flex-wrap: wrap; justify-content: center; gap: 8px;
            max-width: 1200px; margin: 0 auto 28px; padding: 0 20px;
        }}
        .wb-chip {{
            font-size: 0.82em; font-weight: 600; color: #b7bad0; text-decoration: none;
            background: rgba(255, 255, 255, 0.035); border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 999px; padding: 6px 12px; transition: 0.2s;
        }}
        .wb-chip:hover, .wb-chip.active {{
            background: rgba(91, 97, 255, 0.18); border-color: rgba(91, 97, 255, 0.45); color: #fff;
        }}
        .container {{
            display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
            gap: 22px; max-width: 1400px; margin: 0 auto 40px; padding: 0 20px;
        }}
        .spot-card {{
            display: flex; flex-direction: column; text-decoration: none; color: inherit;
            background: rgba(255, 255, 255, 0.03); border-radius: 16px; padding: 15px;
            border: 1px solid rgba(255, 255, 255, 0.06); transition: 0.25s;
        }}
        .spot-card:hover {{
            transform: translateY(-4px); border-color: rgba(91, 97, 255, 0.35);
            background: rgba(255, 255, 255, 0.05);
        }}
        .image-container {{ position: relative; width: 100%; height: 195px; margin-bottom: 12px; border-radius: 10px; overflow: hidden; }}
        .preview-img {{ width: 100%; height: 100%; object-fit: cover; }}
        .no-photo {{ width: 100%; height: 100%; background: rgba(255,255,255,0.03); display:flex; align-items:center; justify-content:center; color:#777; font-weight:600; }}
        .date-badge {{
            position: absolute; top: 10px; right: 10px;
            background: rgba(11, 12, 16, 0.78); color: #8f95ff;
            padding: 5px 10px; border-radius: 8px; font-size: 0.8em; font-weight: 800;
            border: 1px solid rgba(91, 97, 255, 0.25);
        }}
        .info-row {{ font-size: 1em; margin-bottom: 6px; color: #d1d3d8; font-weight: 600; }}
        .info-label {{ color: #8a8d98; font-size: 0.9em; margin-right: 4px; font-weight: 400; }}
        .tag-val {{ color: #8f95ff; font-weight: 700; }}
        .info-coords {{ color: #5b61ff; font-weight: 800; font-size: 1.1em; }}
        .card-desc {{ margin: 6px 0 0; color: #9ca0ad; font-size: 0.88em; line-height: 1.5; }}
        .empty-box {{ grid-column: 1 / -1; text-align: center; padding: 40px 20px; color: #9ca0ad; background: rgba(255,255,255,0.02); border-radius: 14px; border: 1px solid rgba(255,255,255,0.06); }}
        .empty-box a {{ color: #8f95ff; }}
        .footer-text {{
            text-align: center; color: #6e717e; font-size: 0.85em; padding: 22px 20px;
            border-top: 1px solid rgba(255, 255, 255, 0.05); line-height: 1.6;
        }}
        .footer-text a {{ color: #8a8d98; text-decoration: none; font-weight: 600; }}
        .footer-text a:hover {{ color: #5b61ff; }}
        @media (max-width: 768px) {{
            .navbar {{ padding: 10px 14px; }}
            .hero h1 {{ font-size: 1.85em; }}
            .container {{ grid-template-columns: 1fr; padding: 0 14px; }}
        }}
    </style>
</head>
<body>
    <noscript><div><img src="https://mc.yandex.ru/watch/108304864" style="position:absolute; left:-9999px;" alt="" /></div></noscript>
    <header>
        <nav class="navbar" aria-label="Навигация">
            <a href="../" class="nav-btn">← Все точки РР4</a>
            <a href="../" class="logo">RR4 <span>Spots</span></a>
            <a href="https://t.me/rr4spotsbot" target="_blank" rel="noopener noreferrer" class="nav-btn">Предложить точку</a>
        </nav>
    </header>
    <main>
        <section class="hero">
            <div class="breadcrumbs"><a href="../">Главная</a> / {html.escape(wb_name)}</div>
            <h1>Точки клёва — <span>{html.escape(wb_name)}</span></h1>
            <p class="hero-sub">Свежие координаты, клипсы, сборки и наживки на {html.escape(loc_phrase)} (Русская Рыбалка 4). В базе сейчас: <strong>{count}</strong> точек · Обновлено: {html.escape(updated_str)}.</p>
        </section>
        <nav class="wb-nav" aria-label="Все водоёмы РР4">
            {other_links}
        </nav>
        <section class="container" aria-label="Список точек клёва на {html.escape(wb_name)}">
            {cards_html}
        </section>
    </main>
    <footer class="footer-text">
        © 2026 RR4 Spots. Информационный ресурс по игре Русская Рыбалка 4. Почта для связи: <a href="mailto:reqm321@gmail.com">reqm321@gmail.com</a>.<br>
        <a href="../policy.html">Политика конфиденциальности</a> | <a href="../terms.html">Пользовательское соглашение</a>
    </footer>
</body>
</html>
"""


def generate_waterbody_pages(spots_list, out_dir="vodoemy"):
    os.makedirs(out_dir, exist_ok=True)
    updated_str = datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    grouped = {name: [] for name, _, _ in WATERBODIES}
    for s in spots_list:
        wb = s.get("waterbody")
        if wb in grouped:
            grouped[wb].append(s)

    for wb_name, slug, loc_phrase in WATERBODIES:
        wb_spots = sorted(grouped[wb_name], key=lambda x: int(x.get("timestamp") or 0), reverse=True)
        page_html = _render_page_html(wb_name, slug, loc_phrase, wb_spots, updated_str)
        out_path = os.path.join(out_dir, f"{slug}.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(page_html)

    print(f"Сгенерировано {len(WATERBODIES)} страниц водоёмов в {out_dir}/.")


def write_full_sitemap(sitemap_file="sitemap.xml"):
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries = [
        f"""  <url>
    <loc>{SITE_URL}/</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>hourly</changefreq>
    <priority>1.0</priority>
  </url>"""
    ]
    for _, slug, _ in WATERBODIES:
        entries.append(
            f"""  <url>
    <loc>{SITE_URL}/vodoemy/{slug}.html</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>"""
        )
    entries.extend([
        f"""  <url>
    <loc>{SITE_URL}/policy.html</loc>
    <lastmod>2026-04-06T00:00:00Z</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>""",
        f"""  <url>
    <loc>{SITE_URL}/terms.html</loc>
    <lastmod>2026-04-06T00:00:00Z</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>""",
    ])
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(entries) + "\n</urlset>\n"
    with open(sitemap_file, "w", encoding="utf-8") as f:
        f.write(xml_content)
    print(f"Обновлён {sitemap_file} ({len(entries)} URL, {today_iso}).")


if __name__ == "__main__":
    data = json.load(open("spots.json", encoding="utf-8"))
    generate_waterbody_pages(data)
    write_full_sitemap()
