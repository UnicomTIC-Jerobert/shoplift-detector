// frontend/src/App.jsx
import React, { useState, useEffect } from 'react';

function App() {
  const [videos, setVideos] = useState([]);
  const [currentVideo, setCurrentVideo] = useState("");
  const [streamKey, setStreamKey] = useState(Date.now()); // Used to force image refresh

  // Fetch the list of videos when the dashboard loads
  useEffect(() => {
    fetch('http://127.0.0.1:8000/api/videos')
      .then(res => res.json())
      .then(data => {
        setVideos(data.videos);
        if(data.videos.length > 0) setCurrentVideo(data.videos[0]);
      })
      .catch(err => console.error("Error fetching videos:", err));
  }, []);

  // Handle Dropdown Change
  const handleVideoSelect = (e) => {
    const selected = e.target.value;
    setCurrentVideo(selected);

    // Tell backend to change the video stream
    fetch('http://127.0.0.1:8000/api/set_video', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ video_name: selected })
    }).then(() => {
      // Wait 1 second for the backend to start the new video, then refresh the UI feeds
      setTimeout(() => {
        setStreamKey(Date.now());
      }, 1000);
    });
  };

  return (
    <div style={{fontFamily: 'sans-serif', backgroundColor: '#111', color: 'white', minHeight: '100vh', padding: '20px' }}>
      
      {/* Top Navigation / Controls */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '30px', padding: '0 50px' }}>
        <h1 style={{ margin: 0 }}>AI Retail Security Dashboard</h1>
        
        {/* Video Selector UI */}
        <div style={{ backgroundColor: '#222', padding: '10px 20px', borderRadius: '8px', border: '1px solid #444' }}>
          <label style={{ marginRight: '10px', fontWeight: 'bold' }}>Test Footage:</label>
          <select 
            value={currentVideo} 
            onChange={handleVideoSelect}
            style={{ padding: '8px', borderRadius: '5px', backgroundColor: '#333', color: 'white', border: 'none', outline: 'none', cursor: 'pointer' }}
          >
            {videos.length === 0 && <option>No videos found in /videos folder</option>}
            {videos.map((vid, idx) => (
              <option key={idx} value={vid}>{vid}</option>
            ))}
          </select>
        </div>
      </div>
      
      {/* Grid container for cameras */}
      <div style={{ display: 'flex', justifyContent: 'center', gap: '20px', flexWrap: 'wrap' }}>
        
        {/* Camera 1 Container */}
        <div style={{ backgroundColor: '#222', padding: '15px', borderRadius: '10px', boxShadow: '0 4px 8px rgba(0,0,0,0.5)' }}>
          <h2 style={{ margin: '0 0 10px 0', fontSize: '18px', color: '#ff4757' }}>🔴 CAM 1: TOP VIEW (YOLO Tracking)</h2>
          {/* We append ?t=streamKey so React knows to reload the image when we switch videos */}
          <img 
            src={`http://127.0.0.1:8000/video_feed/cam1?t=${streamKey}`} 
            alt="Camera 1 Stream" 
            style={{ width: '768px', height: '364px', objectFit: 'cover', backgroundColor: '#000', borderRadius: '5px' }}
          />
        </div>

        {/* Camera 2 Container */}
        <div style={{ backgroundColor: '#222', padding: '15px', borderRadius: '10px', boxShadow: '0 4px 8px rgba(0,0,0,0.5)' }}>
          <h2 style={{ margin: '0 0 10px 0', fontSize: '18px', color: '#2ed573' }}>🔴 CAM 2: FRONT VIEW (Pose Analysis)</h2>
          <img 
            src={`http://127.0.0.1:8000/video_feed/cam2?t=${streamKey}`} 
            alt="Camera 2 Stream" 
            style={{ width: '768px', height: '364px', objectFit: 'cover', backgroundColor: '#000', borderRadius: '5px' }}
          />
        </div>

      </div>
    </div>
  );
}

export default App;