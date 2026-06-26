# backend/main.py
import math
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

# This allows our two camera threads to share math data
SharedState = {
    "items": [],        # YOLO will put bounding boxes here
    "status": "NORMAL", # Can be NORMAL, HOLDING, or ALERT
    "alert_timer": 0    # Keeps the alert on screen for a few seconds
}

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
        print(f"[{self.name}] Connecting to camera/video...")
        if isinstance(self.src, int):
            self.stream = cv2.VideoCapture(self.src, cv2.CAP_DSHOW)
        else:
            self.stream = cv2.VideoCapture(self.src)

        if not self.stream.isOpened():
            print(f"❌ [{self.name}] ERROR: Could not open video source!")
            return

        print(f"✅ [{self.name}] Source connected successfully!")
        
        # Check if the source is a recorded video file
        is_video_file = isinstance(self.src, str) and (".mp4" in self.src or ".avi" in self.src)

        while not self.stopped:
            grabbed, frame = self.stream.read()
            
            if grabbed:
                with self.lock:
                    self.frame = frame
                
                # If it's a recorded video, slow down the thread to normal playback speed (approx 30 FPS)
                if is_video_file:
                    time.sleep(0.03) 
            else:
                # IF THE VIDEO ENDS, RESTART IT FROM THE BEGINNING (LOOP)
                if is_video_file:
                    self.stream.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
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
# CAM_1_URL = "http://10.36.182.51:8080/video"
# CAM_2_URL = "http://10.36.182.51:8080/video"

CAM_1_URL = "videos/shoplifting_3.mp4" 
CAM_2_URL = "test_mode" # Copies the video to Camera 2 automatically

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
            
            results = model(frame, stream=True, verbose=False)
            
            current_items = []
            for r in results:
                frame = r.plot()
                # --- YOLO MATH: Extract Item Coordinates ---
                for box in r.boxes:
                    cls = int(box.cls[0])
                    class_name = model.names[cls]
                    
                    # We only care about objects you can hold (add more if you want!)
                    if class_name in ['cell phone', 'bottle', 'apple', 'cup', 'book']:
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        current_items.append({"name": class_name, "box": (x1, y1, x2, y2)})
            
            # Save to shared memory for MediaPipe to see
            SharedState["items"] = current_items
                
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
                
            h, w, _ = frame.shape
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pose_results = pose.process(image_rgb)
            
            # Reset status back to normal if alert timer runs out
            if SharedState["alert_timer"] > 0:
                SharedState["alert_timer"] -= 1
            else:
                SharedState["status"] = "NORMAL"

            if pose_results.pose_landmarks:
                mp_drawing.draw_landmarks(frame, pose_results.pose_landmarks, mp_pose.POSE_CONNECTIONS)
                
                # --- MEDIAPIPE MATH: Get Body Coordinates ---
                landmarks = pose_results.pose_landmarks.landmark
                
                # Get Right Wrist and Right Hip coordinates (multiply by frame width/height to get pixels)
                r_wrist = landmarks[mp_pose.PoseLandmark.RIGHT_WRIST]
                r_hip = landmarks[mp_pose.PoseLandmark.RIGHT_HIP]
                
                wrist_x, wrist_y = int(r_wrist.x * w), int(r_wrist.y * h)
                hip_x, hip_y = int(r_hip.x * w), int(r_hip.y * h)

                # Step 1: Check if holding an item (Wrist is inside an item's bounding box)
                is_holding = False
                for item in SharedState["items"]:
                    x1, y1, x2, y2 = item["box"]
                    if x1 < wrist_x < x2 and y1 < wrist_y < y2:
                        is_holding = True
                        if SharedState["status"] != "ALERT":
                            SharedState["status"] = f"HOLDING: {item['name'].upper()}"
                        break

                # Step 2: Check for Concealment (Wrist is near the hip AND holding an item)
                # Calculate distance between wrist and hip using Pythagorean theorem
                distance_to_pocket = math.hypot(wrist_x - hip_x, wrist_y - hip_y)
                
                # If wrist is within 150 pixels of the hip while holding something
                if is_holding and distance_to_pocket < 150:
                    SharedState["status"] = "ALERT: POSSIBLE THEFT!"
                    SharedState["alert_timer"] = 50 # Keep alert on screen for 50 frames

                # --- DRAW THE UI ON THE VIDEO ---
                # Draw Pocket Zone (A circle around the hip)
                cv2.circle(frame, (hip_x, hip_y), 150, (255, 255, 0), 2)
                
                # Draw the Status Text
                color = (0, 255, 0) # Green for Normal
                if "HOLDING" in SharedState["status"]: color = (0, 165, 255) # Orange
                if "ALERT" in SharedState["status"]: color = (0, 0, 255) # Red
                
                cv2.putText(frame, SharedState["status"], (20, 50), 
                            cv2.FONT_HERSHEY_SIMPLEX, 1, color, 3)

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    except Exception as e:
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