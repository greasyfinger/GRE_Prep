import { useNavigate } from 'react-router-dom';
import { Providers } from './Providers';
import { App } from './App';

/**
 * Bridges React Router navigation into the Spectrum provider so Spectrum
 * links/buttons perform client-side navigation. Kept separate from `main.tsx`
 * so the entry file has no component exports (Fast Refresh friendliness).
 */
export function RoutedApp() {
  const navigate = useNavigate();
  return (
    <Providers navigate={(path) => navigate(path)}>
      <App />
    </Providers>
  );
}
