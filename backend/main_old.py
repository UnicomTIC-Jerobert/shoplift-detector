# backend/main.py
import asyncio
import cv2
import time
import threading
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

    def start(self):
        if self.src != "test_mode":
            print(f"Starting thread for {self.name}...")
            threading.Thread(target=self.update, daemon=True).start()
        return self

    def update(self):
        print(f"[{self.name}] Connecting to camera hardware...")
        # CAP_DSHOW is safely put back to make it boot fast on Windows
        if isinstance(self.src, int):
            self.stream = cv2.VideoCapture(self.src, cv2.CAP_DSHOW)
            self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)  
        else:
            self.stream = cv2.VideoCapture(self.src)
            self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not self.stream.isOpened():
            print(f"❌ [{self.name}] ERROR: Windows blocked access to the camera!")
            return

        print(f"✅ [{self.name}] Camera connected successfully!")
        
        while not self.stopped:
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
CAM_1_URL = "http://10.36.182.51:8080/video"
CAM_2_URL = "http://10.36.182.51:8080/video"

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