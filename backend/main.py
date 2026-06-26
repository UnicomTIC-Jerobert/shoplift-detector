# backend/main.py
import asyncio
import cv2
import time
import threading
import urllib.request # Added for zero-lag streaming
import numpy as np    # Added for zero-lag streaming
import mediapipe as mp
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

print("Loading AI Models... Please wait.")
model = YOLO('yolov8n.pt') 
mp_pose = mp.solutions.pose
pose = mp_pose.Pose(min_detection_confidence=0.5, min_tracking_confidence=0.5)
mp_drawing = mp.solutions.drawing_utils
print("AI Models Loaded Successfully!")

class VideoStream:
    def __init__(self, src=0, name="Camera"):
        self.src = src
        self.name = name
        self.stream = None
        self.frame = None
        self.stopped = False
        self.lock = threading.Lock()
        # Check if the source is an IP Webcam JPEG URL
        self.is_http_jpeg = isinstance(self.src, str) and self.src.startswith("http") and self.src.endswith(".jpg")

    def start(self):
        if self.src != "test_mode":
            print(f"Starting thread for {self.name}...")
            threading.Thread(target=self.update, daemon=True).start()
        return self

    def update(self):
        print(f"[{self.name}] Connecting to camera hardware...")
        
        # Only use cv2.VideoCapture if it's NOT the zero-lag jpeg url
        if not self.is_http_jpeg:
            if isinstance(self.src, int):
                self.stream = cv2.VideoCapture(self.src, cv2.CAP_DSHOW)
                self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)  
            else:
                self.stream = cv2.VideoCapture(self.src)
                self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not self.stream.isOpened():
                print(f"❌ [{self.name}] ERROR: Camera blocked or unavailable!")
                return

        print(f"✅ [{self.name}] Camera connected successfully!")
        
        while not self.stopped:
            if self.is_http_jpeg:
                try:
                    # METHOD 2: Fetch single image with timeout so thread doesn't hang on bad wifi
                    req = urllib.request.urlopen(self.src, timeout=1.5)
                    arr = np.array(bytearray(req.read()), dtype=np.uint8)
                    frame = cv2.imdecode(arr, -1)
                    grabbed = frame is not None
                except Exception as e:
                    grabbed = False
                    frame = None
            else:
                # Standard OpenCV Read
                grabbed, frame = self.stream.read()

            if grabbed:
                with self.lock:
                    self.frame = frame
            else:
                print(f"⚠️ [{self.name}] Camera connected, but returning empty frames. Retrying...")
                time.sleep(0.1)
            time.sleep(0.01)

    def read(self):
        with self.lock:
            return self.frame.copy() if self.frame is not None else None

    def stop(self):
        self.stopped = True
        if self.stream is not None:
            self.stream.release()

# --- START CAMERAS ---
# Changed URLs to target the shot.jpg endpoint
CAM_1_URL = "http://192.168.8.183:8080/shot.jpg"
CAM_2_URL = "http://192.168.8.183:8080/shot.jpg"

cam1 = VideoStream(CAM_1_URL, name="CAM 1").start()
cam2 = VideoStream(CAM_2_URL, name="CAM 2").start()

time.sleep(2.0)

def generate_cam1_yolo():
    try:
        while True:
            frame = cam1.read()
            if frame is None:
                time.sleep(0.1)
                continue
            
            # ADDED verbose=False to stop the terminal spam!
            results = model(frame, stream=True, verbose=False)
            for r in results:
                frame = r.plot()
                
            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    except Exception as e:
        pass

def generate_cam2_mediapipe():
    try:
        while True:
            frame = cam1.read() if CAM_2_URL == "test_mode" else cam2.read()
            if frame is None:
                time.sleep(0.1)
                continue
                
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pose_results = pose.process(image_rgb)
            
            if pose_results.pose_landmarks:
                mp_drawing.draw_landmarks(
                    frame, pose_results.pose_landmarks, mp_pose.POSE_CONNECTIONS,
                    mp_drawing.DrawingSpec(color=(245,117,66), thickness=2, circle_radius=2),
                    mp_drawing.DrawingSpec(color=(245,66,230), thickness=2, circle_radius=2)
                )
                
            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    except Exception as e:
        # Silently catch the disconnect error so it doesn't crash the terminal
        pass
    
@app.get("/")
def read_root():
    return {"message": "Backend is running!"}

@app.get("/video_feed/cam1")
def video_feed_cam1():
    return StreamingResponse(generate_cam1_yolo(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/video_feed/cam2")
def video_feed_cam2():
    return StreamingResponse(generate_cam2_mediapipe(), media_type="multipart/x-mixed-replace; boundary=frame")