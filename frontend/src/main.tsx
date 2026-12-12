import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import './styles.css';
import './harbour.css';
import './navigation.css';
import './workflow.css';
import './glass.css';
import './production.css';

// ?theme=light or ?theme=dark overrides the OS colour scheme so both themes can be checked. Without it the OS decides.
try {
  const theme = new URLSearchParams(window.location.search).get('theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch {
  // A blocked URL read leaves the OS preference in charge.
}

const container = document.getElementById('root');
if (!container) {
  throw new Error('The #root element is missing from index.html.');
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
