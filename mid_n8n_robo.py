from flask import Flask, request
import serial, time, json
import os

app = Flask(__name__)

# ============================
# CONFIGURAÇÕES
# ============================

MODO = os.getenv("MODO", "normal")  # "teste" ou "normal"
PORTA = os.getenv("PORTA", "COM4")  # porta serial
BAUD = 9600

# Inicializa Bluetooth só no modo normal
bluetooth = None
if MODO == "normal":
    try:
        bluetooth = serial.Serial(PORTA, BAUD)
        time.sleep(2)
        print(f"[INFO] Conectado à porta {PORTA} em {BAUD} bps")
    except Exception as e:
        print(f"[ERRO] Não foi possível abrir {PORTA}: {e}")
        MODO = "teste"  # fallback automático para modo teste

print(f"[INFO] Middleware iniciado em modo: {MODO.upper()}")

# ============================
# ENDPOINT
# ============================

@app.route('/comandos', methods=['POST'])
def comandos():
    try:
        dados = request.get_json(force=True, silent=True)  # pega JSON enviado pelo N8N
        if not dados:
            return {"status": "erro", "mensagem": "JSON inválido ou vazio"}, 400

        print("Recebido do N8N:", dados)

        if MODO == "normal" and bluetooth:
            # Se for lista de comandos
            if isinstance(dados, list):
                for comando in dados:
                    bluetooth.write((json.dumps(comando) + "\n").encode())
                    print("Enviado ao Arduino:", comando)

                    # respeita o tempo "ms" enviado no JSON (se houver)
                    if "ms" in comando:
                        time.sleep(comando["ms"] / 1000.0)
                    else:
                        time.sleep(0.3)  # pausa padrão

            # Se for apenas um comando
            elif isinstance(dados, dict):
                bluetooth.write((json.dumps(dados) + "\n").encode())
                print("Enviado ao Arduino:", dados)

                if "ms" in dados:
                    time.sleep(dados["ms"] / 1000.0)
        else:
            print("[TESTE] JSON apenas impresso, não enviado ao Arduino.")

        return {"status": "ok", "mensagem": f"Comandos recebidos (modo={MODO})"}
    except Exception as e:
        return {"status": "erro", "mensagem": str(e)}, 500

# ============================
# MAIN
# ============================

if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5005)
