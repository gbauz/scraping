import smtplib
import time
import random
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from openpyxl import load_workbook

# ─────────────────────────────────────────
#   CONFIGURACIÓN — edita estos valores
# ─────────────────────────────────────────
GMAIL_EMAIL    = "koplux4@gmail.com"       # Tu correo Gmail
GMAIL_PASSWORD = "ofrl hebr udxh meoj"
ASUNTO         = "¿Tienen presencia web profesional?"
EXCEL_PATH     = "leads_landing_page_actualizado.xlsx"
LIMITE_DIA     = 100                        # Correos máximos por ejecución
# ─────────────────────────────────────────



def conectar_gmail():
    servidor = smtplib.SMTP("smtp.gmail.com", 587)
    servidor.starttls()
    servidor.login(GMAIL_EMAIL, GMAIL_PASSWORD)
    return servidor


def enviar_correo(servidor, destinatario, mensaje):
    email = MIMEMultipart()
    email["From"]    = GMAIL_EMAIL
    email["To"]      = destinatario
    email["Subject"] = ASUNTO
    email.attach(MIMEText(mensaje, "plain", "utf-8"))
    servidor.sendmail(GMAIL_EMAIL, destinatario, email.as_string())


def main():
    wb = load_workbook(EXCEL_PATH)
    ws = wb.active

    # Columnas: 0=#, 1=Nombre, 2=Email, 3=Ciudad, 4=Sector,
    #           5=Facebook, 6=Mensaje, 7=Estado, 8=Fecha, 9=Respuesta, 10=Notas

    enviados   = 0
    omitidos   = 0
    errores    = 0

    print(f"\n{'─'*50}")
    print(f"  Iniciando envío — límite: {LIMITE_DIA} correos")
    print(f"{'─'*50}\n")

    try:
        servidor = conectar_gmail()
    except Exception as e:
        print(f"❌ No se pudo conectar a Gmail: {e}")
        print("   Verifica tu email y contraseña de aplicación.")
        return

    for row in ws.iter_rows(min_row=2):
        if enviados >= LIMITE_DIA:
            print(f"\n✅ Límite diario alcanzado ({LIMITE_DIA} correos). Vuelve a ejecutar mañana.")
            break

        estado  = row[7].value
        email   = row[2].value
        mensaje = row[6].value
        nombre  = row[1].value

        # Saltar si ya fue enviado o no tiene email
        if not email or not mensaje:
            omitidos += 1
            continue
        if estado and estado.lower() == "enviado":
            omitidos += 1
            continue

        try:
            enviar_correo(servidor, email, mensaje)

            # Marcar como enviado en el Excel
            row[7].value = "Enviado"
            row[8].value = datetime.now().strftime("%Y-%m-%d %H:%M")

            enviados += 1
            print(f"  ✔ [{enviados:03}] {nombre} → {email}")

            # Pausa aleatoria entre 8 y 20 segundos para no parecer bot
            pausa = random.randint(8, 20)
            time.sleep(pausa)

        except Exception as e:
            row[7].value = "Error"
            errores += 1
            print(f"  ✘ Error con {email}: {e}")

    servidor.quit()
    wb.save(EXCEL_PATH)

    print(f"\n{'─'*50}")
    print(f"  Enviados : {enviados}")
    print(f"  Omitidos : {omitidos}  (ya enviados o sin datos)")
    print(f"  Errores  : {errores}")
    print(f"{'─'*50}\n")


if __name__ == "__main__":
    main()