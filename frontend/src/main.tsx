import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { initTheme } from './theme';
import './styles.css';
import './harbour.css';
import './navigation.css';
import './workflow.css';
import './glass.css';
import './production.css';

// Apply URL ?theme=light|dark, saved browser preference, or OS scheme before React mounts.
initTheme();

const container = document.getElementById('root');
if (!container) {
  throw new Error('The #root element is missing from index.html.');
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
