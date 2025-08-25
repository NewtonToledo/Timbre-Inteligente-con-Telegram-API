import RPi.GPIO as GPIO
import time
import subprocess
import logging
import asyncio
import os
import nest_asyncio
from telegram import Bot, Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from concurrent.futures import ThreadPoolExecutor
import threading


# --- CONFIGURACIÓN DEL SISTEMA ---
TOKEN = '7609775960:AAGJLOdGdYhZlmbdC-uFJfRX5-ZwA7gb4ho'  # Asegúrate que sea el correcto
CHAT_ID = "2057869347"
FOTO_PATH = '/home/byron/foto.jpg'
AUDIO_PATH = '/home/byron/audio_temp.ogg'
AUDIO_CONVERTED_PATH = '/home/byron/audio_converted.wav'
PIN_TIMBRE = 17
PIN_BUZZER = 5
# Configuración del log
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Inicializa GPIO
GPIO.setwarnings(False)
GPIO.cleanup()
GPIO.setmode(GPIO.BCM)
GPIO.setup(PIN_TIMBRE, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(PIN_BUZZER, GPIO.OUT)
GPIO.output(PIN_BUZZER, GPIO.LOW)



# Variables globales
loop = asyncio.get_event_loop()
nest_asyncio.apply()
bot = Bot(token=TOKEN)
executor = ThreadPoolExecutor(max_workers=2)

def verificar_dependencias():
    """Verifica que ffmpeg esté instalado"""
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.error("ffmpeg no está instalado. Instálalo con: sudo apt install ffmpeg")
        return False

def convertir_audio(archivo_origen, archivo_destino):
    """Convierte el audio OGG a WAV con configuraciones específicas para mejor reproducción"""
    try:
        # Convertir a WAV con configuraciones específicas
        comando = [
            "ffmpeg", "-y",  # -y para sobrescribir archivos existentes
            "-i", archivo_origen,  # archivo de entrada
            "-acodec", "pcm_s16le",  # codec de audio PCM 16-bit little endian
            "-ar", "22050",  # frecuencia de muestreo 22050 Hz (compatible con la mayoría de altavoces)
            "-ac", "1",  # mono (1 canal)
            "-f", "wav",  # formato WAV
            archivo_destino
        ]
        
        resultado = subprocess.run(comando, capture_output=True, check=True, text=True)
        logger.info("Audio convertido exitosamente")
        return True
        
    except subprocess.CalledProcessError as e:
        logger.error(f"Error al convertir audio: {e}")
        logger.error(f"stderr: {e.stderr}")
        return False

def configurar_audio_sistema():
    """Configura el sistema de audio para mejor reproducción"""
    try:
        # Configurar el volumen del sistema al 80%
        subprocess.run(["amixer", "set", "Master", "80%"], capture_output=True)
        
        # Configurar PCM al 80%
        subprocess.run(["amixer", "set", "PCM", "80%"], capture_output=True)
        
        logger.info("Configuración de audio del sistema aplicada")
        return True
    except Exception as e:
        logger.error(f"Error al configurar audio del sistema: {e}")
        return False

def tomar_foto():
    try:
        subprocess.run(["fswebcam", "-r", "640x480", "--no-banner", FOTO_PATH], 
                      check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Error al tomar foto: {e}")
        return False

def reproducir_sonido_timbre():
    try:
       
        GPIO.output(PIN_BUZZER, GPIO.HIGH)
        time.sleep(1)
        GPIO.output(PIN_BUZZER, GPIO.LOW)
        time.sleep(0.1)
    except Exception as e:
        logger.error(f"Error al reproducir timbre: {e}")

def reproducir_audio(archivo_audio):
    """Reproduce audio con múltiples métodos de respaldo"""
    try:
        # Método 1: Intentar con aplay (más compatible)
        try:
            comando = ["aplay", "-D", "plughw:0,0", archivo_audio]
            resultado = subprocess.run(comando, check=True, capture_output=True, timeout=30)
            logger.info("Audio reproducido con aplay")
            return True
        except subprocess.CalledProcessError:
            logger.warning("aplay falló, intentando con método alternativo")
        
        # Método 2: Usar omxplayer (para Raspberry Pi)
        try:
            comando = ["omxplayer", "-o", "local", archivo_audio]
            resultado = subprocess.run(comando, check=True, capture_output=True, timeout=30)
            logger.info("Audio reproducido con omxplayer")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning("omxplayer no disponible, intentando con mpg123")
        
        # Método 3: Usar mpg123/mpv como respaldo
        try:
            comando = ["mpv", "--no-video", "--volume=80", archivo_audio]
            resultado = subprocess.run(comando, check=True, capture_output=True, timeout=30)
            logger.info("Audio reproducido con mpv")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.error("Ningún reproductor de audio funcionó")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error("Timeout al reproducir audio")
        return False
    except Exception as e:
        logger.error(f"Error general al reproducir audio: {e}")
        return False

async def enviar_foto():
    try:
        if tomar_foto():
            with open(FOTO_PATH, 'rb') as foto:
                await bot.send_photo(chat_id=CHAT_ID, photo=foto, caption="📸 Foto del timbre")
                logger.info("Foto enviada exitosamente")
        else:
            await bot.send_message(chat_id=CHAT_ID, text="❌ Error al tomar la foto")
    except Exception as e:
        logger.error(f"Error al enviar foto: {e}")

def enviar_foto_sync():
    if loop and not loop.is_closed():
        future = asyncio.run_coroutine_threadsafe(enviar_foto(), loop)
        try:
            future.result(timeout=10)
        except Exception as e:
            logger.error(f"Error en enviar_foto_sync: {e}")

def timbre_polling():
    estado_anterior = False
    logger.info("Iniciando monitoreo del timbre...")
    while True:
        try:
            estado_actual = GPIO.input(PIN_TIMBRE)
            if estado_actual and not estado_anterior:
                logger.info("🔔 Timbre presionado")
                reproducir_sonido_timbre()
                enviar_foto_sync()
                time.sleep(2)
            estado_anterior = estado_actual
            time.sleep(0.1)
        except Exception as e:
            logger.error(f"Error en timbre_polling: {e}")
            time.sleep(1)

# Handlers
async def comando_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    mensaje = (
        "🤖 Timbre Inteligente - Opciones disponibles:\n\n"
        "📸 /ahora - Toma una foto en este momento\n"
        "🎵 Envía un audio y se reproducirá automáticamente\n"
        "🔧 /test_audio - Prueba el sistema de audio\n"
        "❓ /ayuda - Muestra este menú"
    )
    await update.message.reply_text(mensaje, parse_mode='Markdown')

async def comando_ahora(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📸 Tomando foto...")
    await enviar_foto()

async def comando_test_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Comando para probar el sistema de audio"""
    await update.message.reply_text("🔧 Probando sistema de audio...")
    
    # Crear un audio de prueba simple
    try:
        # Generar un tono de prueba usando ffmpeg
        comando_test = [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "sine=frequency=1000:duration=2",
            "-ar", "22050",
            "-ac", "1",
            "/home/byron/test_audio.wav"
        ]
        
        subprocess.run(comando_test, capture_output=True, check=True)
        
        # Reproducir el audio de prueba
        exito = reproducir_audio("/home/byron/test_audio.wav")
        
        if exito:
            await update.message.reply_text("✅ Test de audio exitoso")
        else:
            await update.message.reply_text("❌ Falló el test de audio")
            
        # Limpiar archivo de prueba
        try:
            os.remove("/home/byron/test_audio.wav")
        except:
            pass
            
    except Exception as e:
        logger.error(f"Error en test de audio: {e}")
        await update.message.reply_text("❌ Error en el test de audio")

async def manejar_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        await update.message.reply_text("🎵 Descargando audio...")
        
        # Descargar el archivo de audio
        audio_file = await update.message.voice.get_file()
        await audio_file.download_to_drive(AUDIO_PATH)
        
        await update.message.reply_text("🔄 Procesando audio...")
        
        # Convertir el audio para mejor compatibilidad
        if convertir_audio(AUDIO_PATH, AUDIO_CONVERTED_PATH):
            await update.message.reply_text("🎵 Reproduciendo audio...")
            
            # Reproducir el audio convertido en un hilo separado
            def reproducir_async():
                exito = reproducir_audio(AUDIO_CONVERTED_PATH)
                return exito
            
            future = executor.submit(reproducir_async)
            exito = future.result(timeout=35)  # Timeout de 35 segundos
            
            if exito:
                await update.message.reply_text("✅ Audio reproducido exitosamente")
            else:
                await update.message.reply_text("❌ Error al reproducir el audio")
        else:
            await update.message.reply_text("❌ Error al procesar el audio")
            
    except Exception as e:
        logger.error(f"Error al manejar audio: {e}")
        await update.message.reply_text("❌ Error al reproducir el audio")

async def manejar_mensaje_no_reconocido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤔 No entiendo ese comando. Usa /ayuda para ver las opciones disponibles.")

async def main():
    # Verificar dependencias
    if not verificar_dependencias():
        logger.error("Dependencias faltantes. Instala ffmpeg: sudo apt install ffmpeg")
        return
    
    # Configurar sistema de audio
    configurar_audio_sistema()
    
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("ayuda", comando_ayuda))
    app.add_handler(CommandHandler("start", comando_ayuda))
    app.add_handler(CommandHandler("ahora", comando_ahora))
    app.add_handler(CommandHandler("test_audio", comando_test_audio))
    app.add_handler(MessageHandler(filters.VOICE, manejar_audio))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, manejar_mensaje_no_reconocido))

    logger.info("🚀 Sistema de timbre con cámara iniciado")
    logger.info("📱 Bot de Telegram conectado")

    try:
        await bot.send_message(chat_id=CHAT_ID, text="🔔 Sistema de timbre inteligente iniciado y listo para funcionar!")
    except Exception as e:
        logger.error(f"Error al enviar mensaje de inicio: {e}")

    hilo_timbre = threading.Thread(target=timbre_polling, daemon=True)
    hilo_timbre.start()

    await app.run_polling(close_loop=False)

def cleanup():
    logger.info("🧹 Limpiando recursos...")
    GPIO.cleanup()
    executor.shutdown(wait=True)
    
    # Limpiar archivos temporales
    archivos_temp = [FOTO_PATH, AUDIO_PATH, AUDIO_CONVERTED_PATH, "/home/byron/test_audio.wav"]
    for archivo in archivos_temp:
        if os.path.exists(archivo):
            try:
                os.remove(archivo)
            except:
                pass

if __name__ == '__main__':
    try:
        loop.run_until_complete(main())
    except KeyboardInterrupt:
        logger.info("🛑 Interrupción del usuario detectada")
    except Exception as e:
        logger.error(f"Error crítico: {e}")
    finally:
        cleanup()
        logger.info("👋 Sistema terminado")
