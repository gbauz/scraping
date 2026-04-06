"""
Google Maps Scraper - Estudios Arquitectónicos / Diseño de Interiores Ecuador
Exporta: nombre, email, teléfono → leads_ecuador.csv
Requisitos: pip install playwright && playwright install chromium
"""

import asyncio
import csv
import re
from playwright.async_api import async_playwright

# ─────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────
BUSQUEDAS = [  
  "consultorios contables Ecuador",
  "estudios contables Guayaquil",
  "servicios contables Quito",
  "asesoría contable Cuenca",
  "outsourcing contable Ecuador",
  "firmas contables Manta",
  "consultoría tributaria Samborondón",  
  "inmobiliarias Guayaquil",
  "bienes raíces Quito",
  "proyectos inmobiliarios Samborondón",
  "corredores de bienes raíces Ecuador",
  "inmobiliarias Cumbayá",
  "venta de departamentos Manta",
  "gestión inmobiliaria Cuenca",  
  "startups tecnológicas Ecuador",
  "emprendimientos fintech Quito",
  "startups Guayaquil",
  "hubs de innovación Ecuador",
  "startups de software Cuenca",
  "aceleradoras de negocios Ecuador",
  "empresas tech Samborondón",  
  "consultorios jurídicos Quito",
  "estudios jurídicos Guayaquil",
  "abogados corporativos Ecuador",
  "bufetes de abogados Cuenca",
  "asesoría legal Samborondón",
  "estudios jurídicos Manta",
  "servicios legales Ecuador",
  "constructoras en Guayaquil",
  "empresas constructoras Quito",
  "constructoras de edificios Ecuador",
  "proyectos de construcción Cuenca",
  "constructoras Samborondón",
  "ingeniería y construcción Manta",
  "constructoras de casas Cumbayá"
]

ARCHIVO_SALIDA = "leads_ecuador.csv"
MAX_RESULTADOS_POR_BUSQUEDA = 100
DELAY = 2.5  # segundos entre acciones


# ─────────────────────────────────────────────
# AUXILIARES
# ─────────────────────────────────────────────
def extraer_email(texto: str) -> str:
    match = re.search(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', texto)
    return match.group(0) if match else ""

def limpiar_tel(texto: str) -> str:
    return re.sub(r'[^\d+\s\-()]', '', texto).strip()

def ya_existe(nombre: str, lista: list) -> bool:
    return any(r['nombre'].lower() == nombre.lower() for r in lista)


# ─────────────────────────────────────────────
# SCRAPER
# ─────────────────────────────────────────────
async def scrape_google_maps():
    leads = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--lang=es-EC", "--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context(
            locale="es-EC",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            )
        )
        page = await context.new_page()
        page.set_default_timeout(60000)  # 60 segundos de timeout global

        for busqueda in BUSQUEDAS:
            print(f"\n🔍 Buscando: {busqueda}")
            url = f"https://www.google.com/maps/search/{busqueda.replace(' ', '+')}"

            try:
                # ✅ CAMBIO CLAVE: domcontentloaded es mucho más tolerante que networkidle
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                await asyncio.sleep(DELAY)
            except Exception as e:
                print(f"   ⚠️  No se pudo cargar búsqueda: {e}")
                continue

            # Scroll para cargar más resultados
            for _ in range(8):
                try:
                    await page.evaluate("""
                        const feed = document.querySelector('div[role="feed"]');
                        if (feed) feed.scrollBy(0, 1500);
                    """)
                    await asyncio.sleep(1.5)
                except:
                    break

            # Recoger URLs de negocios
            hrefs = []
            try:
                elementos = await page.locator('a[href*="/maps/place/"]').all()
                for el in elementos:
                    href = await el.get_attribute("href")
                    if href and "/maps/place/" in href and href not in hrefs:
                        hrefs.append(href)
            except:
                pass

            hrefs = hrefs[:MAX_RESULTADOS_POR_BUSQUEDA]
            print(f"   → {len(hrefs)} negocios encontrados")

            for i, href in enumerate(hrefs):
                try:
                    await page.goto(href, wait_until="domcontentloaded", timeout=60000)
                    await asyncio.sleep(DELAY)

                    # Nombre
                    nombre = ""
                    try:
                        nombre = await page.locator('h1').first.inner_text(timeout=8000)
                        nombre = nombre.strip()
                    except:
                        pass

                    if not nombre or ya_existe(nombre, leads):
                        continue

                    # ¿Tiene web? → saltar
                    tiene_web = False
                    try:
                        count = await page.locator('a[data-item-id="authority"]').count()
                        if count > 0:
                            tiene_web = True
                    except:
                        pass

                    if tiene_web:
                        print(f"   [{i+1}] {nombre[:40]} — tiene web, SKIP")
                        continue

                    # Teléfono
                    telefono = ""
                    try:
                        tel_el = page.locator('[data-item-id*="phone"]').first
                        aria = await tel_el.get_attribute("aria-label", timeout=5000)
                        if aria:
                            telefono = limpiar_tel(
                                aria.replace("Teléfono:", "").replace("Phone:", "")
                            )
                    except:
                        pass

                    # Email
                    email = ""
                    try:
                        contenido = await page.content()
                        email = extraer_email(contenido)
                    except:
                        pass

                    lead = {
                        "nombre": nombre,
                        "email": email,
                        "telefono": telefono,
                        "tiene_web": "No",
                        "busqueda_origen": busqueda,
                        "url_gmaps": href[:120],
                    }
                    leads.append(lead)
                    print(f"   [{i+1}] ✅ {nombre[:40]} | 📞 {telefono or '—'} | 📧 {email or '—'}")

                except Exception as e:
                    print(f"   [{i+1}] ⚠️  Error en negocio: {e}")
                    continue

        await browser.close()

    return leads


# ─────────────────────────────────────────────
# CSV
# ─────────────────────────────────────────────
def exportar_csv(leads: list, archivo: str):
    if not leads:
        print("\n⚠️  No se encontraron leads.")
        return

    campos = ["nombre", "email", "telefono", "tiene_web", "busqueda_origen", "url_gmaps"]
    with open(archivo, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(leads)

    print(f"\n✅ CSV exportado: {archivo}")
    print(f"   Total leads:  {len(leads)}")
    print(f"   Con email:    {sum(1 for l in leads if l['email'])}")
    print(f"   Con teléfono: {sum(1 for l in leads if l['telefono'])}")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("  SCRAPER GOOGLE MAPS — AGENCIA WEB ECUADOR")
    print("  Arquitectura / Interiorismo sin sitio web")
    print("=" * 55)
    leads = asyncio.run(scrape_google_maps())
    exportar_csv(leads, ARCHIVO_SALIDA)