import ReactDOM from 'react-dom/client';
import App from './App';
import ErrorBoundary from './ErrorBoundary';

// Third-party stylesheets.
import 'leaflet/dist/leaflet.css';
import 'leaflet.markercluster/dist/MarkerCluster.css';
import 'leaflet.markercluster/dist/MarkerCluster.Default.css';
import 'ag-grid-community/styles/ag-grid.css';
import 'ag-grid-community/styles/ag-theme-quartz.css';
import 'rc-slider/assets/index.css';

// Leaflet default-icon asset fix (must run before any map renders).
import './leafletIconFix';

// App styles.
import './index.css';

// NOTE: React.StrictMode is intentionally omitted. Its double-invoke behaviour
// in dev causes react-leaflet to throw "Map container is already initialized".
ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <ErrorBoundary>
    <App />
  </ErrorBoundary>
);
