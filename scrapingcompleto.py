"""
Facebook Scraper - Leads Ecuador (Contables, Inmobiliarias, Tech, Legal, Constructoras)
Exporta: nombre, email, teléfono → leads_facebook_ecuador.csv

Requisitos:
    pip install playwright && playwright install chromium

IMPORTANTE:
    - Facebook requiere estar logueado para ver datos completos.
    - El script abrirá el navegador en modo visible (headless=False) para que
      puedas iniciar sesión manualmente la primera vez.
    - Tras el login, las cookies se guardan en fb_session.json y se reusan.
    - Facebook bloquea scrapers agresivos: el DELAY está calibrado para ser
      lo más discreto posible.
"""

import asyncio
import csv
import json
import re
import os
from playwright.async_api import async_playwright

# ─────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────
BUSQUEDAS = [
    # Contables
    "consultorios contables Ecuador",
    "estudios contables Guayaquil",
    "servicios contables Quito",
    "asesoría contable Cuenca",
    "outsourcing contable Ecuador",
    "firmas contables Manta",
    "consultoría tributaria Samborondón",
    # Inmobiliarias
    "inmobiliarias Guayaquil",
    "bienes raíces Quito",
    "proyectos inmobiliarios Samborondón",
    "corredores de bienes raíces Ecuador",
    "inmobiliarias Cumbayá",
    "venta de departamentos Manta",
    "gestión inmobiliaria Cuenca",
    # Tech / Startups
    "startups tecnológicas Ecuador",
    "emprendimientos fintech Quito",
    "startups Guayaquil",
    "hubs de innovación Ecuador",
    "startups de software Cuenca",
    "aceleradoras de negocios Ecuador",
    "empresas tech Samborondón",
    # Jurídicos
    "consultorios jurídicos Quito",
    "estudios jurídicos Guayaquil",
    "abogados corporativos Ecuador",
    "bufetes de abogados Cuenca",
    "asesoría legal Samborondón",
    "estudios jurídicos Manta",
    "servicios legales Ecuador",
    # Constructoras
    "constructoras en Guayaquil",
    "empresas constructoras Quito",
    "constructoras de edificios Ecuador",
    "proyectos de construcción Cuenca",
    "constructoras Samborondón",
    "ingeniería y construcción Manta",
    "constructoras de casas Cumbayá",
]

ARCHIVO_SALIDA       = "leads_facebook_ecuador.csv"
ARCHIVO_COOKIES      = "fb_session.json"
MAX_PAG_POR_BUSQUEDA = 20   # páginas de resultados a revisar por búsqueda
DELAY                = 3.5  # segundos entre acciones (no bajar de 2.5)
DELAY_PAGINA         = 4.0  # espera al cargar cada página de negocio

# Regex SOLO celulares Ecuador:
#   09XXXXXXXX        → formato local  (10 dígitos, empieza en 09)
#   +593 9XXXXXXXX    → formato internacional
REGEX_CELULAR = r'(\+?593\s?9\d{8}|09\d{8})'


# ─────────────────────────────────────────────
# AUXILIARES
# ─────────────────────────────────────────────
def extraer_email(texto: str) -> str:
    match = re.search(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', texto)
    if match:
        email = match.group(0)
        # Excluir emails de Facebook/Meta (falsos positivos)
        if any(d in email for d in ["facebook.com", "fb.com", "meta.com", "sentry.io"]):
            return ""
        return email
    return ""

def limpiar_tel(texto: str) -> str:
    """Normaliza el número a formato local 09XXXXXXXXX (10 dígitos)."""
    digits = re.sub(r'[^\d]', '', texto)
    # Convertir +5939XXXXXXXX → 09XXXXXXXXX
    if digits.startswith('5939'):
        digits = '0' + digits[3:]
    # Verificar que tenga exactamente 10 dígitos y empiece en 09
    if len(digits) == 10 and digits.startswith('09'):
        return digits
    return texto.strip()

def ya_existe(nombre: str, lista: list) -> bool:
    return any(r['nombre'].lower() == nombre.lower() for r in lista)

def tiene_sitio_web(contenido: str) -> bool:
    """Detecta si la página menciona un sitio web externo."""
    patrones = [
        r'https?://(?!www\.facebook\.com|fb\.com|l\.facebook\.com)[^\s"\'<>]+',
        r'www\.[a-zA-Z0-9\-]+\.[a-zA-Z]{2,}',
    ]
    for pat in patrones:
        if re.search(pat, contenido):
            return True
    return False


# ─────────────────────────────────────────────
# LOGIN / SESIÓN
# ─────────────────────────────────────────────
async def cargar_o_crear_sesion(context, page):
    """
    Si existe fb_session.json, carga las cookies.
    Si no, abre facebook.com para que el usuario haga login manual,
    luego guarda las cookies para la próxima vez.
    """
    if os.path.exists(ARCHIVO_COOKIES):
        print("🍪  Cargando sesión guardada...")
        with open(ARCHIVO_COOKIES, "r") as f:
            cookies = json.load(f)
        await context.add_cookies(cookies)
        await page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)

        # Verificar que seguimos logueados
        if "login" in page.url or await page.locator('[data-testid="royal_email"]').count() > 0:
            print("⚠️  Sesión expirada. Iniciando login manual...")
            os.remove(ARCHIVO_COOKIES)
            await login_manual(context, page)
    else:
        print("🔐  No hay sesión guardada. Abriendo Facebook para login manual...")
        await login_manual(context, page)


async def login_manual(context, page):
    """Espera a que el usuario haga login manualmente."""
    await page.goto("https://www.facebook.com/login", wait_until="domcontentloaded", timeout=60000)
    print("\n" + "="*55)
    print("  👉  Inicia sesión en la ventana del navegador.")
    print("  El script continuará automáticamente al detectar")
    print("  que ya estás logueado (espera hasta 120 seg).")
    print("="*55 + "\n")

    # Esperar hasta que desaparezca el formulario de login
    try:
        await page.wait_for_url(
            lambda url: "facebook.com" in url and "login" not in url,
            timeout=120000
        )
    except:
        print("⚠️  Tiempo agotado esperando login. Verifica e intenta de nuevo.")
        return

    await asyncio.sleep(3)
    # Guardar cookies
    cookies = await context.cookies()
    with open(ARCHIVO_COOKIES, "w") as f:
        json.dump(cookies, f, indent=2)
    print("✅  Login exitoso. Cookies guardadas en fb_session.json")


# ─────────────────────────────────────────────
# EXTRAER DATOS DE UNA PÁGINA DE NEGOCIO
# ─────────────────────────────────────────────
async def extraer_datos_pagina(page, url: str, busqueda: str, index: int) -> dict | None:
    """Visita la URL de una página de Facebook y extrae nombre, email, teléfono celular."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(DELAY_PAGINA)

        # Scroll suave para activar lazy-load
        await page.evaluate("window.scrollBy(0, 600)")
        await asyncio.sleep(1.5)

        # ── Nombre ──────────────────────────────────────────────────────
        nombre = ""
        for selector in [
            'h1[class*="x1heor9g"]',
            'h1',
            '[data-testid="page-title"]',
        ]:
            try:
                el = page.locator(selector).first
                if await el.count() > 0:
                    nombre = (await el.inner_text(timeout=5000)).strip()
                    if nombre:
                        break
            except:
                pass

        if not nombre:
            # Fallback: título de la pestaña
            nombre = (await page.title()).replace("| Facebook", "").replace("- Facebook", "").strip()

        if not nombre:
            return None

        # ── Teléfono (solo celulares Ecuador) ────────────────────────────
        telefono = ""
        contenido_pagina = await page.content()

        # Buscar en el HTML de la página principal
        tel_match = re.search(REGEX_CELULAR, contenido_pagina)
        if tel_match:
            telefono = limpiar_tel(tel_match.group(0))

        # Intentar también el panel "Acerca de" si no se encontró celular
        if not telefono:
            try:
                about_link = page.locator('a[href*="/about"]').first
                if await about_link.count() > 0:
                    await about_link.click()
                    await asyncio.sleep(2.5)
                    contenido_about = await page.content()
                    tel_match2 = re.search(REGEX_CELULAR, contenido_about)
                    if tel_match2:
                        telefono = limpiar_tel(tel_match2.group(0))
                    # Aprovechar para buscar email también en /about
                    contenido_pagina += contenido_about
            except:
                pass

        # ── Email ─────────────────────────────────────────────────────────
        email = extraer_email(contenido_pagina)

        # ── ¿Tiene sitio web? ─────────────────────────────────────────────
        tiene_web = tiene_sitio_web(contenido_pagina)

        return {
            "nombre":          nombre,
            "email":           email,
            "telefono":        telefono,
            "tiene_web":       "Sí" if tiene_web else "No",
            "busqueda_origen": busqueda,
            "url_facebook":    url[:150],
        }

    except Exception as e:
        print(f"   [{index}] ⚠️  Error al procesar página: {e}")
        return None


# ─────────────────────────────────────────────
# BÚSQUEDA EN FACEBOOK
# ─────────────────────────────────────────────
async def buscar_paginas_facebook(page, busqueda: str) -> list:
    """
    Usa la búsqueda de Facebook (filtro: Páginas) para obtener URLs de negocios.
    """
    query = busqueda.replace(" ", "%20")
    url_busqueda = f"https://www.facebook.com/search/pages/?q={query}"

    urls_encontradas = []

    try:
        await page.goto(url_busqueda, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(DELAY)
    except Exception as e:
        print(f"   ⚠️  Error cargando búsqueda: {e}")
        return urls_encontradas

    # Scroll para cargar más resultados
    for scroll_num in range(MAX_PAG_POR_BUSQUEDA):
        try:
            # Extraer links de páginas antes de cada scroll
            elementos = await page.locator('a[href*="facebook.com/"]').all()
            for el in elementos:
                href = await el.get_attribute("href")
                if href and is_pagina_negocio(href) and href not in urls_encontradas:
                    urls_encontradas.append(href)

            # Scroll hacia abajo
            prev_count = len(urls_encontradas)
            await page.evaluate("window.scrollBy(0, 1800)")
            await asyncio.sleep(2.5)

            # Si no hay nuevos resultados tras 2 scrolls seguidos, parar
            if scroll_num > 1 and len(urls_encontradas) == prev_count:
                break

        except Exception as e:
            print(f"   ⚠️  Error durante scroll: {e}")
            break

    return list(set(urls_encontradas))


def is_pagina_negocio(href: str) -> bool:
    """
    Filtra URLs para quedarse solo con páginas de negocios/perfiles,
    descartando links internos de Facebook.
    """
    excluir = [
        "/search/", "/groups/", "/events/", "/marketplace/",
        "/hashtag/", "/stories/", "/reels/", "/login",
        "/policies/", "/help/", "/about/", "?comment_id",
        "?__cft__", "/photos/", "/videos/", "/posts/",
        "l.facebook.com",
    ]
    if not href.startswith("https://www.facebook.com/"):
        return False
    for ex in excluir:
        if ex in href:
            return False

    # Debe tener al menos un segmento de ruta (el nombre de la página)
    ruta = href.replace("https://www.facebook.com/", "").split("?")[0]
    return len(ruta) > 2 and "/" not in ruta.rstrip("/")


# ─────────────────────────────────────────────
# SCRAPER PRINCIPAL
# ─────────────────────────────────────────────
async def scrape_facebook():
    leads = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,  # Visible: necesario para login y evitar bloqueos
            args=[
                "--lang=es-EC",
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = await browser.new_context(
            locale="es-EC",
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        page.set_default_timeout(60000)

        # ── Login ──────────────────────────────────────────────────────
        await cargar_o_crear_sesion(context, page)

        # ── Iterar búsquedas ───────────────────────────────────────────
        for busqueda in BUSQUEDAS:
            print(f"\n🔍 Buscando: {busqueda}")

            urls = await buscar_paginas_facebook(page, busqueda)
            print(f"   → {len(urls)} páginas encontradas")

            for i, url in enumerate(urls):
                datos = await extraer_datos_pagina(page, url, busqueda, i + 1)

                if not datos:
                    continue
                if ya_existe(datos["nombre"], leads):
                    print(f"   [{i+1}] ⏭️  Duplicado: {datos['nombre'][:40]}")
                    continue

                leads.append(datos)
                estado = f"📞 {datos['telefono'] or '—'} | 📧 {datos['email'] or '—'} | 🌐 Web: {datos['tiene_web']}"
                print(f"   [{i+1}] ✅ {datos['nombre'][:40]} | {estado}")

                # Pausa cortés entre páginas
                await asyncio.sleep(DELAY)

        await browser.close()

    return leads


# ─────────────────────────────────────────────
# EXPORTAR CSV
# ─────────────────────────────────────────────
def exportar_csv(leads: list, archivo: str):
    if not leads:
        print("\n⚠️  No se encontraron leads.")
        return

    campos = ["nombre", "email", "telefono", "tiene_web", "busqueda_origen", "url_facebook"]
    with open(archivo, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(leads)

    print(f"\n✅  CSV exportado: {archivo}")
    print(f"   Total leads:       {len(leads)}")
    print(f"   Con email:         {sum(1 for l in leads if l['email'])}")
    print(f"   Con teléfono:      {sum(1 for l in leads if l['telefono'])}")
    print(f"   Sin sitio web:     {sum(1 for l in leads if l['tiene_web'] == 'No')}")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("  SCRAPER FACEBOOK — AGENCIA WEB ECUADOR")
    print("  Contables / Inmobiliarias / Tech / Legal")
    print("  Constructoras — sin sitio web")
    print("=" * 55)
    leads = asyncio.run(scrape_facebook())
    exportar_csv(leads, ARCHIVO_SALIDA)