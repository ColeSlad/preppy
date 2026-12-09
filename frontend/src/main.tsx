import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import Library from "./pages/Library";
import Interview from "./pages/Interview";
import FeedbackPage from "./pages/Feedback";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <header className="topbar">
        <Link to="/" className="brand">preppy</Link>
        <span className="tagline">mock interviews for multi-part questions</span>
      </header>
      <Routes>
        <Route path="/" element={<Library />} />
        <Route path="/interview/:id" element={<Interview />} />
        <Route path="/interview/:id/feedback" element={<FeedbackPage />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
