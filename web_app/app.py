from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
import paho.mqtt.client as mqtt
import json
import threading
import time

app = Flask(__name__)
CORS(app)

# ===================== MQTT CONFIG =====================
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883

COMMAND_TOPIC = "robot/commands"
FALL_TOPIC = "robot/fall_alert"

latest_lock = threading.Lock()
latest_fall_event = {
    "type": "FALL_ALERT",
    "room": None,
    "detected": False,
    "level": "CLEAR",
    "message": "",
    "received_at": None,
}

def on_fall_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Fall-listener connected to MQTT.")
        client.subscribe(FALL_TOPIC)
        print(f"Subscribed to {FALL_TOPIC}")
    else:
        print("Fall-listener failed connect, rc=", rc)

def on_fall_message(client, userdata, msg):
    global latest_fall_event
    try:
        payload = json.loads(msg.payload.decode("utf-8"))

        # normalize + add timestamp (helps dashboard dedupe)
        payload.setdefault("type", "FALL_ALERT")
        payload.setdefault("room", None)
        payload.setdefault("detected", False)
        payload.setdefault("level", "RED" if payload.get("detected") else "CLEAR")
        payload.setdefault("message", "")
        payload["received_at"] = time.time()

        with latest_lock:
            latest_fall_event = payload

        print("Received FALL event:", payload)
    except Exception as e:
        print("Error parsing FALL event:", e)

def start_fall_listener():
    client = mqtt.Client()
    client.on_connect = on_fall_connect
    client.on_message = on_fall_message
    client.connect(BROKER_HOST, BROKER_PORT, 60)
    client.loop_forever()

def send_mqtt_command(command: str):
    try:
        print(f"Publishing to MQTT: {command}")
        client = mqtt.Client()
        client.connect(BROKER_HOST, BROKER_PORT, 60)
        client.loop_start()
        client.publish(COMMAND_TOPIC, command)
        client.loop_stop()
        client.disconnect()
        print("Publish successful.")
    except Exception as e:
        print("MQTT Publish failed:", e)

# ===================== ROUTES =====================
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/send", methods=["POST"])
def send():
    data = request.json or {}
    room_number = data.get("room")
    command = f"go_to_room_{room_number}"
    send_mqtt_command(command)
    return jsonify({"status": "Command sent", "command": command})

@app.route("/fall_status", methods=["GET"])
def fall_status():
    with latest_lock:
        return jsonify(latest_fall_event)

# ===================== MAIN =====================
if __name__ == "__main__":
    t = threading.Thread(target=start_fall_listener, daemon=True)
    t.start()
    app.run(debug=True, port=5050)
