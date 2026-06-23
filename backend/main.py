# backend/main.py
import cv2
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from ultralytics import YOLO # Import YOLO

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load the YOLOv8-nano model (It will automatically download a small file the first time)
# Using 'yolov8n.pt' for maximum speed on CPU
model = YOLO('yolov8n.pt') 

def generate_frames():
    camera = cv2.VideoCapture(0) # 0 is your built-in webcam
    
    while True:
        success, frame = camera.read()
        if not success:
            break
        else:
            # --- AI PROCESSING START ---
            # Run YOLOv8 inference on the frame
            # stream=True keeps memory usage low
            results = model(frame, stream=True) 
            
            for r in results:
                # .plot() automatically draws the bounding boxes and labels onto the frame
                annotated_frame = r.plot() 
            # --- AI PROCESSING END ---

            # Encode the newly ANNOTATED frame instead of the raw frame
            ret, buffer = cv2.imencode('.jpg', annotated_frame)
            frame_bytes = buffer.tobytes()
            
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.get("/")
def read_root():
    return {"message": "AI Security Backend is running!"}

@app.get("/video_feed")
def video_feed():
    return StreamingResponse(generate_frames(), media_type="multipart/x-mixed-replace; boundary=frame")