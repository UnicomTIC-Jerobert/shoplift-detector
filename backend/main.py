# backend/main.py
import os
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
from pydantic import BaseModel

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
            
    def change_source(self, new_src):
        print(f"[{self.name}] Changing video source to {new_src}...")
        self.stop()
        time.sleep(0.5) # Give the old thread time to cleanly exit
        self.src = new_src
        self.stopped = False
        self.start() # Start a new thread with the new video

# --- START CAMERAS ---
# CAM_1_URL = "http://10.36.182.51:8080/video"
# CAM_2_URL = "http://10.36.182.51:8080/video"

CAM_1_URL = "videos/shoplifting_4.mp4" 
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
                for box in r.boxes:
                    cls = int(box.cls[0])
                    class_name = model.names[cls]
                    
                    # Track ALL objects except the 'person' themselves
                    if class_name != 'person':
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        # Calculate the center point of the object
                        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2 
                        current_items.append({"name": class_name, "box": (x1, y1, x2, y2), "center": (cx, cy)})
            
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
            
            if SharedState["alert_timer"] > 0:
                SharedState["alert_timer"] -= 1
            else:
                SharedState["status"] = "NORMAL"

            if pose_results.pose_landmarks:
                mp_drawing.draw_landmarks(frame, pose_results.pose_landmarks, mp_pose.POSE_CONNECTIONS)
                
                landmarks = pose_results.pose_landmarks.landmark
                
                # --- GET BOTH HANDS AND BOTH HIPS ---
                r_wrist = landmarks[mp_pose.PoseLandmark.RIGHT_WRIST]
                l_wrist = landmarks[mp_pose.PoseLandmark.LEFT_WRIST]
                r_hip = landmarks[mp_pose.PoseLandmark.RIGHT_HIP]
                l_hip = landmarks[mp_pose.PoseLandmark.LEFT_HIP]
                
                rw_x, rw_y = int(r_wrist.x * w), int(r_wrist.y * h)
                lw_x, lw_y = int(l_wrist.x * w), int(l_wrist.y * h)
                rh_x, rh_y = int(r_hip.x * w), int(r_hip.y * h)
                lh_x, lh_y = int(l_hip.x * w), int(l_hip.y * h)

                hands = [rw_x, lw_x], [rw_y, lw_y] # Right Hand [0], Left Hand [1]
                hips = [(rh_x, rh_y), (lh_x, lh_y)]

                is_holding = False
                active_hand_idx = None # Track which hand grabbed the item

                # Step 1: Check if EITHER hand is near ANY object's center
                for idx in range(2): # 0 is Right, 1 is Left
                    hx, hy = hands[0][idx], hands[1][idx]
                    
                    for item in SharedState["items"]:
                        cx, cy = item["center"]
                        dist_to_item = math.hypot(hx - cx, hy - cy)
                        
                        # If a wrist is within 100 pixels of the center of an object
                        if dist_to_item < 100: 
                            is_holding = True
                            active_hand_idx = idx
                            if SharedState["status"] != "ALERT":
                                SharedState["status"] = f"HOLDING: {item['name'].upper()}"
                            break
                    if is_holding: break

                # Step 2: Check Concealment (If the holding hand moves to EITHER pocket)
                if is_holding and active_hand_idx is not None:
                    hx, hy = hands[0][active_hand_idx], hands[1][active_hand_idx]
                    
                    for hip_x, hip_y in hips:
                        dist_to_pocket = math.hypot(hx - hip_x, hy - hip_y)
                        if dist_to_pocket < 150:
                            SharedState["status"] = "ALERT: POSSIBLE THEFT!"
                            SharedState["alert_timer"] = 50 
                            break

                # --- DRAW UI ---
                # Draw Pocket Zones (Left and Right Hips)
                cv2.circle(frame, (rh_x, rh_y), 150, (255, 255, 0), 2)
                cv2.circle(frame, (lh_x, lh_y), 150, (255, 255, 0), 2)
                
                color = (0, 255, 0)
                if "HOLDING" in SharedState["status"]: color = (0, 165, 255)
                if "ALERT" in SharedState["status"]: color = (0, 0, 255)
                
                cv2.putText(frame, SharedState["status"], (20, 50), 
                            cv2.FONT_HERSHEY_SIMPLEX, 1, color, 3)

            ret, buffer = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n' b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    except Exception as e:
        pass

# --- NEW VIDEO MANAGEMENT ENDPOINTS ---

class VideoRequest(BaseModel):
    video_name: str

@app.get("/api/videos")
def get_available_videos():
    """Scans the 'videos' folder and returns a list of mp4 files"""
    try:
        if not os.path.exists("videos"):
            return {"videos": []}
        files = [f for f in os.listdir("videos") if f.endswith(".mp4") or f.endswith(".avi")]
        return {"videos": files}
    except Exception as e:
        return {"videos": []}

@app.post("/api/set_video")
def set_video_source(req: VideoRequest):
    """Changes the active video source dynamically"""
    video_path = f"videos/{req.video_name}"
    
    # 1. Reset the AI State so old bounding boxes disappear
    SharedState["items"] = []
    SharedState["status"] = "NORMAL"
    SharedState["alert_timer"] = 0
    
    # 2. Tell Camera 1 to switch videos (Camera 2 is in test_mode, so it will automatically follow Camera 1)
    cam1.change_source(video_path)
    
    return {"status": "success", "playing": req.video_name}

# ... (Keep your @app.get("/") and video_feed endpoints here)

@app.get("/")
def read_root():
    return {"message": "Backend is running!"}

@app.get("/video_feed/cam1")
def video_feed_cam1():
    return StreamingResponse(generate_cam1_yolo(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/video_feed/cam2")
def video_feed_cam2():
    return StreamingResponse(generate_cam2_mediapipe(), media_type="multipart/x-mixed-replace; boundary=frame")

