// frontend/src/App.jsx
import React from 'react';

function App() {
  return (
    <div style={{ padding: '20px', fontFamily: 'sans-serif' }}>
      <h1>Security Dashboard - Live View</h1>
      <div style={{ border: '2px solid black', display: 'inline-block', padding: '10px' }}>
        <h2>Camera 1 (Test)</h2>
        <img 
          src="http://127.0.0.1:8000/video_feed" 
          alt="Live Camera Stream" 
          style={{ width: '640px', height: '480px', backgroundColor: '#ccc' }}
        />
      </div>
    </div>
  );
}

export default App;