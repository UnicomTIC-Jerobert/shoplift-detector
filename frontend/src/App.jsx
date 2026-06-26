// frontend/src/App.jsx
import React from 'react';

function App() {
  return (
    <div style={{ padding: '20px', fontFamily: 'sans-serif', backgroundColor: '#111', color: 'white', minHeight: '100vh' }}>
      <h1 style={{ textAlign: 'center', marginBottom: '30px' }}>AI Retail Security Dashboard</h1>
      
      {/* Grid container for cameras */}
      <div style={{ display: 'flex', justifyContent: 'center', gap: '20px', flexWrap: 'wrap' }}>
        
        {/* Camera 1 Container */}
        <div style={{ backgroundColor: '#222', padding: '15px', borderRadius: '10px', boxShadow: '0 4px 8px rgba(0,0,0,0.5)' }}>
          <h2 style={{ margin: '0 0 10px 0', fontSize: '18px', color: '#ff4757' }}>🔴 CAM 1: TOP VIEW (YOLO Tracking)</h2>
          <img 
            src="http://127.0.0.1:8000/video_feed/cam1" 
            alt="Camera 1 Stream" 
            style={{ width: '600px', height: '450px', objectFit: 'cover', backgroundColor: '#000', borderRadius: '5px' }}
          />
        </div>

        {/* Camera 2 Container */}
        <div style={{ backgroundColor: '#222', padding: '15px', borderRadius: '10px', boxShadow: '0 4px 8px rgba(0,0,0,0.5)' }}>
          <h2 style={{ margin: '0 0 10px 0', fontSize: '18px', color: '#2ed573' }}>🔴 CAM 2: FRONT VIEW (Pose Analysis)</h2>
          <img 
            src="http://127.0.0.1:8000/video_feed/cam2" 
            alt="Camera 2 Stream" 
            style={{ width: '600px', height: '450px', objectFit: 'cover', backgroundColor: '#000', borderRadius: '5px' }}
          />
        </div>

      </div>
    </div>
  );
}

export default App;