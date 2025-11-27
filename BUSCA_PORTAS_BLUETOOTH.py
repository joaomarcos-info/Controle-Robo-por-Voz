import serial.tools.list_ports

ports = serial.tools.list_ports.comports()
for port in ports:
    print("Dispositivo:", port.device)
    print("Descrição:", port.description)
    print("Hardware ID:", port.hwid)
    print("-" * 40)
