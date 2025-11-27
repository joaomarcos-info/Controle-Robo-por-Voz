import os
import time
import json
import threading

from flask import Flask, request
import serial

import cv2
from cvzone.HandTrackingModule import HandDetector
from gestures import GESTURES  # arquivo externo com o mapa de gestos

# ============================
# CONFIGURAÇÕES GERAIS
# ============================

MODO = os.getenv("MODO", "normal")  # "teste" ou "normal"
PORTA = os.getenv("PORTA", "COM4")  # porta serial (ajuste)
BAUD = 9600

bluetooth = None
serial_lock = threading.Lock()

def init_bluetooth():
    global bluetooth, MODO
    if MODO == "normal":
        try:
            bluetooth = serial.Serial(PORTA, BAUD)
            time.sleep(2)
            print(f"[INFO] Conectado à porta {PORTA} em {BAUD} bps")
        except Exception as e:
            print(f"[ERRO] Não foi possível abrir {PORTA}: {e}")
            MODO = "teste"  # fallback automático
    print(f"[INFO] Middleware iniciado em modo: {MODO.upper()}")

def enviar_bluetooth(dados_json):
    """
    Envia um dicionário (JSON) para o robô via Bluetooth.
    Usado tanto pelo Flask (voz) quanto pelos gestos.
    """
    global bluetooth, MODO
    if MODO != "normal" or bluetooth is None:
        print("[TESTE] JSON apenas impresso, não enviado ao Arduino:", dados_json)
        return

    try:
        linha = json.dumps(dados_json) + "\n"
        with serial_lock:
            bluetooth.write(linha.encode())
        print("[INFO] Enviado ao Arduino:", dados_json)
    except Exception as e:
        print("[ERRO] Falha ao enviar via Bluetooth:", e)


# ============================
# API FLASK (CONTROLE POR VOZ)
# ============================

app = Flask(__name__)

@app.route('/comandos', methods=['POST'])
def comandos():
    """
    Endpoint que recebe comandos do n8n (voz).
    Pode receber:
      - Um único comando: {"cmd": "frente", "ms": 500}
      - Uma lista de comandos: [{"cmd":"frente","ms":500}, {...}, ...]
    """
    try:
        dados = request.get_json(force=True, silent=True)
        if not dados:
            return {"status": "erro", "mensagem": "JSON inválido ou vazio"}, 400

        print("[HTTP] Recebido do N8N:", dados)

        # Se for lista de comandos
        if isinstance(dados, list):
            for comando in dados:
                enviar_bluetooth(comando)

                # respeita o tempo "ms" enviado no JSON (se houver)
                if "ms" in comando:
                    time.sleep(comando["ms"] / 1000.0)
                else:
                    time.sleep(0.3)  # pausa padrão

        # Se for apenas um comando
        elif isinstance(dados, dict):
            enviar_bluetooth(dados)

            if "ms" in dados:
                time.sleep(dados["ms"] / 1000.0)

        return {"status": "ok", "mensagem": f"Comandos recebidos (modo={MODO})"}

    except Exception as e:
        print("[ERRO] /comandos:", e)
        return {"status": "erro", "mensagem": str(e)}, 500


def iniciar_flask():
    """
    Roda o servidor Flask em uma thread separada.
    """
    app.run(host="0.0.0.0", port=5005, debug=False, use_reloader=False)


# ======================================
# CONTROLE POR GESTOS (OpenCV + cvzone)
# ======================================

def controle_por_gestos():
    detector = HandDetector(detectionCon=0.8, maxHands=1)
    video = cv2.VideoCapture(0)

    # ⚠️ Se a câmera não abrir, não derruba o sistema.
    if not video.isOpened():
        print("[AVISO] Câmera não encontrada ou não pôde ser aberta.")
        print("[AVISO] Continuando apenas com controle via N8N (sem gestos).")
        return  # Sai da função, mas o Flask continua rodando

    ultimo_comando = None
    ultima_vez = 0

    while True:
        ret, frame = video.read()
        if not ret:
            print("[ERRO] Não conseguiu ler da câmera durante a execução.")
            print("[AVISO] Encerrando módulo de gestos, mantendo apenas N8N.")
            break

        frame = cv2.flip(frame, 1)

        hands, img = detector.findHands(frame)

        if hands:
            lmList = hands[0]
            fingerUp = tuple(detector.fingersUp(lmList))  # transforma em tupla

            # se o gesto existe no mapa
            if fingerUp in GESTURES:
                comando = GESTURES[fingerUp]
            else:
                comando = "parar"

            cv2.putText(frame, f"Comando: {comando}", (300, 460),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)

            agora = time.time()

            # envia comando somente se:
            # - ele mudou
            # - ou passou 0.2s (para sinal contínuo)
            if comando != ultimo_comando or (agora - ultima_vez) > 0.2:
                enviar_bluetooth({"cmd": comando, "ms": 200})
                ultimo_comando = comando
                ultima_vez = agora

        else:
            # se perdeu a mão: parar
            if ultimo_comando != "parar":
                enviar_bluetooth({"cmd": "parar", "ms": 200})
                ultimo_comando = "parar"

        cv2.imshow("Car Controller - Gestos", frame)

        k = cv2.waitKey(1)
        if k == ord("k"):
            print("[INFO] Tecla 'k' pressionada. Encerrando módulo de gestos.")
            break

    video.release()
    cv2.destroyAllWindows()


# ============================
# MAIN
# ============================

if __name__ == '__main__':
    init_bluetooth()

    # Thread para o Flask (controle por voz / n8n)
    t_flask = threading.Thread(target=iniciar_flask, daemon=True)
    t_flask.start()

    # Tenta rodar o módulo de gestos.
    # Se der problema na câmera, só o N8N continua funcionando.
    try:
        controle_por_gestos()
    except Exception as e:
        print("[ERRO] Falha inesperada no módulo de gestos:", e)
        print("[AVISO] Mantendo apenas controle via N8N.")

    # Mantém o programa vivo para o Flask continuar respondendo
    print("[INFO] Módulo de gestos finalizado. Controle via N8N continua ativo.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[INFO] Encerrando programa.")
